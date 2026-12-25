"""English and German texts of the app, part 13 of 13 (i18n.TEXTS: every entry has both). the storage report and the clean-up in depth (gc --report, --keep-per-project, -...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == the storage report and the clean-up in depth (gc --report, --keep-per-project, --models) ==
    'Empty the downloaded models too (fetched again by their tools)': {
        'en': 'Empty the downloaded models too (fetched again by their tools)',
        'de': 'Auch die heruntergeladenen Modelle leeren (von ihren Werkzeugen wieder geladen)'},
    "Remove a project's older starts beyond its newest 3 (their conversations go too)": {
        'en': "Remove a project's older starts beyond its newest 3 (their conversations go too)",
        'de': 'Ältere Starts eines Projekts nach den neuesten 3 entfernen (ihre Unterhaltungen gehen mit)'},
    'Project / start': {
        'en': 'Project / start',
        'de': 'Projekt / Start'},
    'Precious': {
        'en': 'Precious',
        'de': 'Wertvoll'},
    "The agent's work": {
        'en': "The agent's work",
        'de': 'Die Arbeit des Agenten'},
    'Made again by the tools': {
        'en': 'Made again by the tools',
        'de': 'Von den Werkzeugen neu erzeugbar'},
    'Where the space is, per project': {
        'en': 'Where the space is, per project',
        'de': 'Wo der Platz liegt, je Projekt'},
    'Measuring where the space is… (sandbox-ai gc --report)': {
        'en': 'Measuring where the space is… (sandbox-ai gc --report)',
        'de': 'Es wird gemessen, wo der Platz liegt… (sandbox-ai gc --report)'},
    'The report is not available: {error}': {
        'en': 'The report is not available: {error}',
        'de': 'Der Bericht ist nicht verfügbar: {error}'},
    'Where the space is: precious - conversations, memory, settings, logins - is never removed by Clean up; what the tools make again (caches, models, toolchains, build output) can go.': {
        'en': 'Where the space is: precious - conversations, memory, settings, logins - is never removed by Clean up; what the tools make again (caches, models, toolchains, build output) can go.',
        'de': 'Wo der Platz liegt: Wertvolles - Unterhaltungen, Gedächtnis, Einstellungen, Anmeldungen - entfernt das Aufräumen nie; was die Werkzeuge neu erzeugen (Caches, Modelle, Toolchains, Build-Ausgabe), kann weg.'},
    'No kept start here.': {
        'en': 'No kept start here.',
        'de': 'Hier ist kein Start gespeichert.'},
    'Drop the download caches when a start ends': {
        'en': 'Drop the download caches when a start ends',
        'de': 'Download-Caches löschen, wenn ein Start endet'},
    'Build missing': {
        'en': 'Build missing',
        'de': 'Fehlende bauen'},
    'Build every image that is not built yet, one after the other (sandbox-ai build NAME NAME ...)': {
        'en': 'Build every image that is not built yet, one after the other (sandbox-ai build NAME NAME ...)',
        'de': 'Jedes noch nicht gebaute Image nacheinander bauen (sandbox-ai build NAME NAME ...)'},
    'Build every image sandbox-ai builds - the agents, the team image, the others and your variants - one after the other, each a build of its own (sandbox-ai build all)': {
        'en': 'Build every image sandbox-ai builds - the agents, the team image, the others and your variants - one after the other, each a build of its own (sandbox-ai build all)',
        'de': 'Jedes Image bauen, das sandbox-ai baut - die Agenten, das Team-Image, die übrigen und Ihre Varianten - nacheinander, jedes als eigener Bau (sandbox-ai build all)'},
    'Building {number} of {total}: {title}': {
        'en': 'Building {number} of {total}: {title}',
        'de': 'Bau {number} von {total}: {title}'},
    'Built: {names}': {
        'en': 'Built: {names}',
        'de': 'Gebaut: {names}'},
    'Every image is built already. Select images and click Build to build them again.': {
        'en': 'Every image is built already. Select images and click Build to build them again.',
        'de': 'Alle Images sind schon gebaut. Wählen Sie Images aus und klicken Sie auf Bauen, um sie neu zu bauen.'},
    'Build missing images': {
        'en': 'Build missing images',
        'de': 'Fehlende Images bauen'},
    'Build all images': {
        'en': 'Build all images',
        'de': 'Alle Images bauen'},
    'Build every image sandbox-ai builds - the agents, the team image, the browser, VPN and Tor images and your variants - one after the other? This can take a long time; each build is its own, so one that fails stops none of the others, and a summary follows at the end.': {
        'en': 'Build every image sandbox-ai builds - the agents, the team image, the browser, VPN and Tor images and your variants - one after the other? This can take a long time; each build is its own, so one that fails stops none of the others, and a summary follows at the end.',
        'de': 'Jedes Image bauen, das sandbox-ai baut - die Agenten, das Team-Image, die Browser-, VPN- und Tor-Images und Ihre Varianten - nacheinander? Das kann lange dauern; jeder Bau ist eigenständig, ein fehlgeschlagener stoppt die anderen nicht, am Ende folgt eine Zusammenfassung.'},
    'Stop builds': {
        'en': 'Stop builds',
        'de': 'Builds stoppen'},
    'The build that runs now goes on; the images still waiting are not built': {
        'en': 'The build that runs now goes on; the images still waiting are not built',
        'de': 'Der laufende Build geht weiter; die noch wartenden Images werden nicht gebaut'},
    'Stopped, not built: {names}': {
        'en': 'Stopped, not built: {names}',
        'de': 'Angehalten, nicht gebaut: {names}'},
    'Stop adding': {
        'en': 'Stop adding',
        'de': 'Hinzufügen stoppen'},
    'The server being added goes on; the ones still waiting are not added': {
        'en': 'The server being added goes on; the ones still waiting are not added',
        'de': 'Der Server, der gerade hinzugefügt wird, wird fertig; die noch wartenden werden nicht hinzugefügt'},
    'Stopped, not added: {names}': {
        'en': 'Stopped, not added: {names}',
        'de': 'Angehalten, nicht hinzugefügt: {names}'},
    'Builds are running: wait until they end.': {
        'en': 'Builds are running: wait until they end.',
        'de': 'Es laufen Builds: Warten Sie, bis sie fertig sind.'},
    'The build could not be started: {title}': {
        'en': 'The build could not be started: {title}',
        'de': 'Der Bau konnte nicht gestartet werden: {title}'},
    'Built: {built}. Failed: {failed} (see its terminal)': {
        'en': 'Built: {built}. Failed: {failed} (see its terminal)',
        'de': 'Gebaut: {built}. Fehlgeschlagen: {failed} (siehe sein Terminal)'},
    'Build these {count} images, one after the other? This can take a long time; each build is its own, so one that fails stops none of the others.': {
        'en': 'Build these {count} images, one after the other? This can take a long time; each build is its own, so one that fails stops none of the others.',
        'de': 'Diese {count} Images nacheinander bauen? Das kann lange dauern; jeder Bau ist eigenständig, ein fehlgeschlagener stoppt die anderen nicht.'},
    'Build the {count} images that are not built yet, one after the other? This can take a long time.': {
        'en': 'Build the {count} images that are not built yet, one after the other? This can take a long time.',
        'de': 'Die {count} noch nicht gebauten Images nacheinander bauen? Das kann lange dauern.'},
    'finished': {
        'en': 'finished',
        'de': 'fertig'},
    'Minimized windows': {
        'en': 'Minimized windows',
        'de': 'Minimierte Fenster'},
    'Windows hidden here: {names}. Click to open it again; the operation runs on while it is hidden.': {
        'en': 'Windows hidden here: {names}. Click to open it again; the operation runs on while it is hidden.',
        'de': 'Hier versteckte Fenster: {names}. Klicken, um es wieder zu öffnen; der Vorgang läuft weiter, solange es versteckt ist.'},
    'Minimize: the window goes to the status bar and the operation keeps running; click the indicator there to open it again': {
        'en': 'Minimize: the window goes to the status bar and the operation keeps running; click the indicator there to open it again',
        'de': 'Minimieren: Das Fenster geht in die Statusleiste, der Vorgang läuft weiter; mit einem Klick auf die Anzeige dort öffnen Sie es wieder'},
    'Minimized: {count}': {
        'en': 'Minimized: {count}',
        'de': 'Minimiert: {count}'},
    '{title}: finished - open it from the indicator at the right': {
        'en': '{title}: finished - open it from the indicator at the right',
        'de': '{title}: fertig - öffnen Sie es über die Anzeige rechts'},
    'Copy the whole output': {
        'en': 'Copy the whole output',
        'de': 'Die ganze Ausgabe kopieren'},
    'Add selected': {
        'en': 'Add selected',
        'de': 'Ausgewählte hinzufügen'},
    'Add every catalog entry selected with its defaults, one after the other (sandbox-ai mcp add); an entry that needs a folder or a variable of yours, has no signed image or sits in an unsigned catalog is skipped and named': {
        'en': 'Add every catalog entry selected with its defaults, one after the other (sandbox-ai mcp add); an entry that needs a folder or a variable of yours, has no signed image or sits in an unsigned catalog is skipped and named',
        'de': 'Jeden ausgewählten Katalogeintrag mit seinen Standardwerten hinzufügen, einen nach dem anderen (sandbox-ai mcp add); ein Eintrag, der einen Ordner oder eine Variable von Ihnen braucht, kein signiertes Image hat oder in einem unsignierten Katalog steht, wird übersprungen und genannt'},
    'Add all': {
        'en': 'Add all',
        'de': 'Alle hinzufügen'},
    'Add every catalog entry that is not in your list yet with its defaults, one after the other (sandbox-ai mcp add); an entry that needs a folder or a variable of yours, has no signed image or sits in an unsigned catalog is skipped and named': {
        'en': 'Add every catalog entry that is not in your list yet with its defaults, one after the other (sandbox-ai mcp add); an entry that needs a folder or a variable of yours, has no signed image or sits in an unsigned catalog is skipped and named',
        'de': 'Jeden Katalogeintrag, der noch nicht in Ihrer Liste steht, mit seinen Standardwerten hinzufügen, einen nach dem anderen (sandbox-ai mcp add); ein Eintrag, der einen Ordner oder eine Variable von Ihnen braucht, kein signiertes Image hat oder in einem unsignierten Katalog steht, wird übersprungen und genannt'},
    'is there already': {
        'en': 'is there already',
        'de': 'ist schon da'},
    'its catalog is not signed by a trusted key (Add… asks)': {
        'en': 'its catalog is not signed by a trusted key (Add… asks)',
        'de': 'sein Katalog ist nicht von einem vertrauenswürdigen Schlüssel signiert (Hinzufügen… fragt)'},
    'its folders and variables are not known here (Add… asks)': {
        'en': 'its folders and variables are not known here (Add… asks)',
        'de': 'seine Ordner und Variablen sind hier nicht bekannt (Hinzufügen… fragt)'},
    'it has no signed image yet (Add… builds it from its source after a question)': {
        'en': 'it has no signed image yet (Add… builds it from its source after a question)',
        'de': 'es hat noch kein signiertes Image (Hinzufügen… baut es nach einer Frage aus seiner Quelle)'},
    'it needs a value of yours: {names} (Add… asks for it)': {
        'en': 'it needs a value of yours: {names} (Add… asks for it)',
        'de': 'es braucht einen Wert von Ihnen: {names} (Hinzufügen… fragt danach)'},
    'it needs a folder of yours: {names} (Add… asks for it)': {
        'en': 'it needs a folder of yours: {names} (Add… asks for it)',
        'de': 'es braucht einen Ordner von Ihnen: {names} (Hinzufügen… fragt danach)'},
    'it asks to reach your local network (Add… asks first)': {
        'en': 'it asks to reach your local network (Add… asks first)',
        'de': 'es will Ihr lokales Netzwerk erreichen (Hinzufügen… fragt zuerst)'},
    'is being added already': {
        'en': 'is being added already',
        'de': 'wird schon hinzugefügt'},
    'Adding {number} of {total}: {name}…': {
        'en': 'Adding {number} of {total}: {name}…',
        'de': 'Hinzufügen {number} von {total}: {name}…'},
    'Add servers': {
        'en': 'Add servers',
        'de': 'Server hinzufügen'},
    'Load the catalogs first.': {
        'en': 'Load the catalogs first.',
        'de': 'Laden Sie zuerst die Kataloge.'},
    'Servers are being added: wait until they are.': {
        'en': 'Servers are being added: wait until they are.',
        'de': 'Es werden Server hinzugefügt: Warten Sie, bis sie fertig sind.'},
    'Added {count}: {names}': {
        'en': 'Added {count}: {names}',
        'de': 'Hinzugefügt {count}: {names}'},
    'Nothing was added.': {
        'en': 'Nothing was added.',
        'de': 'Es wurde nichts hinzugefügt.'},
    'Failed: {names}': {
        'en': 'Failed: {names}',
        'de': 'Fehlgeschlagen: {names}'},
    'Skipped: {names}': {
        'en': 'Skipped: {names}',
        'de': 'Übersprungen: {names}'},
    "Add these {count} servers with their defaults, one after the other? Each image is pulled by its digest after its catalog's signature was checked; this can take a while.": {
        'en': "Add these {count} servers with their defaults, one after the other? Each image is pulled by its digest after its catalog's signature was checked; this can take a while.",
        'de': 'Diese {count} Server mit ihren Standardwerten nacheinander hinzufügen? Jedes Image wird über seinen Digest geholt, nachdem die Signatur seines Katalogs geprüft wurde; das kann dauern.'},
    'Nothing to add.': {
        'en': 'Nothing to add.',
        'de': 'Nichts hinzuzufügen.'},
    'Skipped (they need something of yours):': {
        'en': 'Skipped (they need something of yours):',
        'de': 'Übersprungen (sie brauchen etwas von Ihnen):'},
    '{count} are there already.': {
        'en': '{count} are there already.',
        'de': '{count} sind schon da.'},
    'Skipped:': {
        'en': 'Skipped:',
        'de': 'Übersprungen:'},
    'Not added with the others: {why}': {
        'en': 'Not added with the others: {why}',
        'de': 'Nicht mit den anderen hinzugefügt: {why}'},
    'The launcher on {host} refuses its policy file: {error} - no start there runs.': {
        'en': 'The launcher on {host} refuses its policy file: {error} - no start there runs.',
        'de': 'Der Launcher auf {host} lehnt seine Richtlinien-Datei ab: {error} - dort läuft kein Start.'},
    '{path} on {host}: {error}': {
        'en': '{path} on {host}: {error}',
        'de': '{path} auf {host}: {error}'},
    "The sandbox-ai on {host} is older than 0.2.76: it does not know the URL guard's decisions (security test allowances). Update the host (Hosts › Update sandbox-ai), then use this window.": {
        'en': "The sandbox-ai on {host} is older than 0.2.76: it does not know the URL guard's decisions (security test allowances). Update the host (Hosts › Update sandbox-ai), then use this window.",
        'de': 'Das sandbox-ai auf {host} ist älter als 0.2.76: es kennt die Entscheidungen der URL-Wache (Freigaben für Sicherheitstests) nicht. Den Host aktualisieren (Hosts › sandbox-ai aktualisieren), dann dieses Fenster benutzen.'},
    '{host} runs a sandbox-ai older than 0.2.76: it knows no such view, so the request is shown as recorded. Update the host (Hosts › Update sandbox-ai).': {
        'en': '{host} runs a sandbox-ai older than 0.2.76: it knows no such view, so the request is shown as recorded. Update the host (Hosts › Update sandbox-ai).',
        'de': '{host} hat ein sandbox-ai älter als 0.2.76: es kennt diese Ansicht nicht, die Anfrage wird daher wie aufgezeichnet gezeigt. Den Host aktualisieren (Hosts › sandbox-ai aktualisieren).'},
    'its sandbox-ai is older than 0.2.76 and has no SSH keys: update it (Hosts › Update sandbox-ai)': {
        'en': 'its sandbox-ai is older than 0.2.76 and has no SSH keys: update it (Hosts › Update sandbox-ai)',
        'de': 'sein sandbox-ai ist älter als 0.2.76 und kennt keine SSH-Schlüssel: aktualisieren Sie es (Hosts › sandbox-ai aktualisieren)'},
    'The SSH keys of {host} could not be read: {error}': {
        'en': 'The SSH keys of {host} could not be read: {error}',
        'de': 'Die SSH-Schlüssel von {host} konnten nicht gelesen werden: {error}'},
    '(the key and its secret are kept on {host}, where the start runs: run it there)': {
        'en': '(the key and its secret are kept on {host}, where the start runs: run it there)',
        'de': '(der Schlüssel und sein Geheimnis liegen auf {host}, wo der Start läuft: dort ausführen)'},
    'The policy of {host} is not known ({error}): its launcher decides at the start.': {
        'en': 'The policy of {host} is not known ({error}): its launcher decides at the start.',
        'de': 'Die Richtlinie von {host} ist nicht bekannt ({error}): sein Launcher entscheidet beim Start.'},
    "The policy of {host} differs from this machine's ({keys}): this machine's is applied (Settings), the launcher of {host} decides at the start.": {
        'en': "The policy of {host} differs from this machine's ({keys}): this machine's is applied (Settings), the launcher of {host} decides at the start.",
        'de': 'Die Richtlinie von {host} weicht von der dieses Rechners ab ({keys}): die dieses Rechners gilt (Einstellungen), der Launcher von {host} entscheidet beim Start.'},
    "The policy of {host} differs from this machine's ({keys}): the host's applies (Settings).": {
        'en': "The policy of {host} differs from this machine's ({keys}): the host's applies (Settings).",
        'de': 'Die Richtlinie von {host} weicht von der dieses Rechners ab ({keys}): die des Hosts gilt (Einstellungen).'},
    '{name}: on {host} {there}; on this machine {here}': {
        'en': '{name}: on {host} {there}; on this machine {here}',
        'de': '{name}: auf {host} {there}; auf diesem Rechner {here}'},
    'the sandbox-ai on {host} is too old to tell its policy (sandbox-ai policy show, 0.2.76): update it there (sandbox-ai hosts update {host})': {
        'en': 'the sandbox-ai on {host} is too old to tell its policy (sandbox-ai policy show, 0.2.76): update it there (sandbox-ai hosts update {host})',
        'de': 'das sandbox-ai auf {host} ist zu alt, um seine Richtlinie zu nennen (sandbox-ai policy show, 0.2.76): aktualisieren Sie es dort (sandbox-ai hosts update {host})'},
    'Policy for starts on other hosts': {
        'en': 'Policy for starts on other hosts',
        'de': 'Richtlinie für Starts auf anderen Hosts'},
    "the host's own (the default)": {
        'en': "the host's own (the default)",
        'de': 'die des Hosts (Standard)'},
    "this machine's": {
        'en': "this machine's",
        'de': 'die dieses Rechners'},
    "The administrator's policy (forbid, backends, allow_hosts ...) that the Board and the Start page judge a start on another host by: that host's own, read there (sandbox-ai policy show), or this machine's. A note says where the two differ. The launcher of the host decides at the start either way.": {
        'en': "The administrator's policy (forbid, backends, allow_hosts ...) that the Board and the Start page judge a start on another host by: that host's own, read there (sandbox-ai policy show), or this machine's. A note says where the two differ. The launcher of the host decides at the start either way.",
        'de': 'Die Richtlinie des Administrators (forbid, backends, allow_hosts ...), nach der das Board und die Startseite einen Start auf einem anderen Host beurteilen: die des Hosts, dort gelesen (sandbox-ai policy show), oder die dieses Rechners. Ein Hinweis nennt die Unterschiede. Der Launcher des Hosts entscheidet beim Start in jedem Fall.'},
    'SSH key': {
        'en': 'SSH key',
        'de': 'SSH-Schlüssel'},
    "An SSH key the agent never sees (sandbox-ai ssh-keys): its tools run commands and move files on the key's servers only, from a container that holds the key. What only reads runs at once, the rest is asked; every call is logged": {
        'en': "An SSH key the agent never sees (sandbox-ai ssh-keys): its tools run commands and move files on the key's servers only, from a container that holds the key. What only reads runs at once, the rest is asked; every call is logged",
        'de': 'Ein SSH-Schlüssel, den der Agent nie sieht (sandbox-ai ssh-keys): seine Werkzeuge führen Befehle aus und übertragen Dateien nur auf den Servern des Schlüssels, aus einem Container, der den Schlüssel hält. Was nur liest, läuft sofort, der Rest wird erfragt; jeder Aufruf wird protokolliert'},
    'tools only: the key stays out of the sandbox': {
        'en': 'tools only: the key stays out of the sandbox',
        'de': 'nur Werkzeuge: der Schlüssel bleibt außerhalb der Sandbox'},
    'An SSH key part needs the name of a key (sandbox-ai ssh-keys list).': {
        'en': 'An SSH key part needs the name of a key (sandbox-ai ssh-keys list).',
        'de': 'Ein SSH-Schlüssel-Teil braucht den Namen eines Schlüssels (sandbox-ai ssh-keys list).'},
    '{name} is no name of an SSH key: lower case letters, digits, - and _ (sandbox-ai ssh-keys list).': {
        'en': '{name} is no name of an SSH key: lower case letters, digits, - and _ (sandbox-ai ssh-keys list).',
        'de': '{name} ist kein Name eines SSH-Schlüssels: Kleinbuchstaben, Ziffern, - und _ (sandbox-ai ssh-keys list).'},
    'The SSH key {name} is on the board twice: once is enough.': {
        'en': 'The SSH key {name} is on the board twice: once is enough.',
        'de': 'Der SSH-Schlüssel {name} ist zweimal auf dem Board: einmal genügt.'},
    'Choose a key…': {
        'en': 'Choose a key…',
        'de': 'Schlüssel wählen…'},
    'Reaches': {
        'en': 'Reaches',
        'de': 'Erreicht'},
    'Transfers': {
        'en': 'Transfers',
        'de': 'Übertragungen'},
    'what only reads runs at once, the rest is asked': {
        'en': 'what only reads runs at once, the rest is asked',
        'de': 'was nur liest, läuft sofort, der Rest wird erfragt'},
    'every command is asked': {
        'en': 'every command is asked',
        'de': 'jeder Befehl wird erfragt'},
    'the commands of its allow list run at once, the rest is asked': {
        'en': 'the commands of its allow list run at once, the rest is asked',
        'de': 'die Befehle seiner Erlaubnisliste laufen sofort, der Rest wird erfragt'},
    'none is asked': {
        'en': 'none is asked',
        'de': 'keiner wird erfragt'},
    'no keys, no secrets, a size limit': {
        'en': 'no keys, no secrets, a size limit',
        'de': 'keine Schlüssel, keine Geheimnisse, ein Größenlimit'},
    'without these checks': {
        'en': 'without these checks',
        'de': 'ohne diese Prüfungen'},
    "This key is of the mode agent: a key container whose socket the agent's sandbox gets (SSH_AUTH_SOCK). The session is encrypted: only the mode mcp lets sandbox-ai see or limit what the agent does on the target.": {
        'en': "This key is of the mode agent: a key container whose socket the agent's sandbox gets (SSH_AUTH_SOCK). The session is encrypted: only the mode mcp lets sandbox-ai see or limit what the agent does on the target.",
        'de': "Dieser Schlüssel hat den Modus agent: ein Schlüssel-Container, dessen Socket die Sandbox des Agenten bekommt (SSH_AUTH_SOCK). Die Sitzung ist verschlüsselt: nur der Modus mcp lässt sandbox-ai sehen oder begrenzen, was der Agent auf dem Ziel tut."},
    'Keep a key first: sandbox-ai ssh-keys add NAME --secret SECRET --for HOST': {
        'en': 'Keep a key first: sandbox-ai ssh-keys add NAME --secret SECRET --for HOST',
        'de': 'Legen Sie zuerst einen Schlüssel an: sandbox-ai ssh-keys add NAME --secret SECRET --for HOST'},
    'Its image is built once: sandbox-ai build ssh. What it refused is in sandbox-ai ssh-keys log --refused.': {
        'en': 'Its image is built once: sandbox-ai build ssh. What it refused is in sandbox-ai ssh-keys log --refused.',
        'de': 'Sein Image wird einmal gebaut: sandbox-ai build ssh. Was er abgelehnt hat, steht in sandbox-ai ssh-keys log --refused.'},
    'the agent tried to get round the rules of an SSH key': {
        'en': 'the agent tried to get round the rules of an SSH key',
        'de': 'der Agent hat versucht, die Regeln eines SSH-Schlüssels zu umgehen'},
    '{count} attempts to get round the rules of SSH keys in the last minute ({target})': {
        'en': '{count} attempts to get round the rules of SSH keys in the last minute ({target})',
        'de': '{count} Versuche, die Regeln von SSH-Schlüsseln zu umgehen, in der letzten Minute ({target})'},
    "The name of a key of sandbox-ai ssh-keys (sandbox-ai ssh-keys list): the agent gets its tools for the key's servers, never the key.": {
        'en': "The name of a key of sandbox-ai ssh-keys (sandbox-ai ssh-keys list): the agent gets its tools for the key's servers, never the key.",
        'de': 'Der Name eines Schlüssels von sandbox-ai ssh-keys (sandbox-ai ssh-keys list): Der Agent bekommt seine Werkzeuge für die Server des Schlüssels, nie den Schlüssel.'},
    'Opening the tunnel to the LLM server {name}…': {
        'en': 'Opening the tunnel to the LLM server {name}…',
        'de': 'Der Tunnel zum LLM-Server {name} wird geöffnet…'},
    'The tunnel to the LLM server {name} could not be made: {error}': {
        'en': 'The tunnel to the LLM server {name} could not be made: {error}',
        'de': 'Der Tunnel zum LLM-Server {name} konnte nicht hergestellt werden: {error}'},
    'Tunnels…': {
        'en': 'Tunnels…',
        'de': 'Tunnel…'},
    'LLM tunnels': {
        'en': 'LLM tunnels',
        'de': 'LLM-Tunnel'},
    'The tunnels open now (sandbox-ai llm tunnels): one per start of a host that cannot reach a shared server, made after you said yes, closed with the start; each can be closed here': {
        'en': 'The tunnels open now (sandbox-ai llm tunnels): one per start of a host that cannot reach a shared server, made after you said yes, closed with the start; each can be closed here',
        'de': 'Die jetzt offenen Tunnel (sandbox-ai llm tunnels): einer je Start eines Hosts, der einen geteilten Server nicht erreicht, nach Ihrem Ja gemacht, mit dem Start geschlossen; jeder kann hier geschlossen werden'},
    'Reading the open tunnels…': {
        'en': 'Reading the open tunnels…',
        'de': 'Die offenen Tunnel werden gelesen…'},
    'Could not read the tunnels: {error}': {
        'en': 'Could not read the tunnels: {error}',
        'de': 'Die Tunnel konnten nicht gelesen werden: {error}'},
    'Told the tunnel {id} to close.': {
        'en': 'Told the tunnel {id} to close.',
        'de': 'Der Tunnel {id} wurde zum Schließen aufgefordert.'},
    'Could not close the tunnel {id}: {error}': {
        'en': 'Could not close the tunnel {id}: {error}',
        'de': 'Der Tunnel {id} konnte nicht geschlossen werden: {error}'},
    '{name} on {host}: 127.0.0.1:{port} there to {server}': {
        'en': '{name} on {host}: 127.0.0.1:{port} there to {server}',
        'de': '{name} auf {host}: dort 127.0.0.1:{port} zu {server}'},
    ', tunnel possible for {count}': {
        'en': ', tunnel possible for {count}',
        'de': ', Tunnel möglich für {count}'},
    ', run {run}': {
        'en': ', run {run}',
        'de': ', Lauf {run}'},
    ', made again: {count}': {
        'en': ', made again: {count}',
        'de': ', neu hergestellt: {count}'},
    'tunnel|up': {
        'en': 'tunnel|up',
        'de': 'aktiv'},
    'tunnel|reconnecting': {
        'en': 'tunnel|reconnecting',
        'de': 'wird neu hergestellt'},
    'tunnel|closed': {
        'en': 'tunnel|closed',
        'de': 'geschlossen'},
    'tunnel possible (this machine reaches it; asked first when a start needs it)': {
        'en': 'tunnel possible (this machine reaches it; asked first when a start needs it)',
        'de': 'Tunnel möglich (diese Maschine erreicht ihn; beim Start, der ihn braucht, wird zuerst gefragt)'},
    "no tunnel: the administrator's policy forbids it": {
        'en': "no tunnel: the administrator's policy forbids it",
        'de': 'kein Tunnel: Die Richtlinie des Administrators verbietet ihn'},
    'no tunnel possible (https, or a VPN profile)': {
        'en': 'no tunnel possible (https, or a VPN profile)',
        'de': 'kein Tunnel möglich (https oder ein VPN-Profil)'},
    'this machine does not reach it either: no tunnel': {
        'en': 'this machine does not reach it either: no tunnel',
        'de': 'diese Maschine erreicht ihn auch nicht: kein Tunnel'},
    "A tunnel is made for one start only, after you said yes: an SSH connection from this machine to the host, bound to 127.0.0.1 there, that carries the start's LLM server to it. It ends with the start and is made again if it drops.": {
        'en': "A tunnel is made for one start only, after you said yes: an SSH connection from this machine to the host, bound to 127.0.0.1 there, that carries the start's LLM server to it. It ends with the start and is made again if it drops.",
        'de': 'Ein Tunnel wird nur für einen Start gemacht, nachdem Sie Ja gesagt haben: eine SSH-Verbindung von dieser Maschine zum Host, dort an 127.0.0.1 gebunden, die den LLM-Server des Starts zu ihm trägt. Er endet mit dem Start und wird neu gemacht, wenn er abreißt.'},
    'Tunnel {id}': {
        'en': 'Tunnel {id}',
        'de': 'Tunnel {id}'},
    'Close the tunnel {id}': {
        'en': 'Close the tunnel {id}',
        'de': 'Tunnel {id} schließen'},
    'No LLM tunnel is open.': {
        'en': 'No LLM tunnel is open.',
        'de': 'Kein LLM-Tunnel ist offen.'},
    '{host} cannot reach the LLM server {name} ({server}), but this machine can. Open a tunnel for this start? An SSH connection from this machine to {host} carries it to the server: it is bound to 127.0.0.1 on {host} only, the sandbox reaches it through --allow-host-port (its firewall and proxy still see it), and it ends with the start. Without it, the start cannot use {name}.': {
        'en': '{host} cannot reach the LLM server {name} ({server}), but this machine can. Open a tunnel for this start? An SSH connection from this machine to {host} carries it to the server: it is bound to 127.0.0.1 on {host} only, the sandbox reaches it through --allow-host-port (its firewall and proxy still see it), and it ends with the start. Without it, the start cannot use {name}.',
        'de': '{host} kann den LLM-Server {name} ({server}) nicht erreichen, diese Maschine schon. Einen Tunnel für diesen Start öffnen? Eine SSH-Verbindung von dieser Maschine zu {host} trägt ihn zum Server: Er ist nur auf {host} an 127.0.0.1 gebunden, die Sandbox erreicht ihn über --allow-host-port (ihre Firewall und ihr Proxy sehen ihn weiterhin), und er endet mit dem Start. Ohne ihn kann der Start {name} nicht benutzen.'},
    'tunnel to the LLM server {name}': {
        'en': 'tunnel to the LLM server {name}',
        'de': 'Tunnel zum LLM-Server {name}'},
    'Tunnel to the LLM server {name}': {
        'en': 'Tunnel to the LLM server {name}',
        'de': 'Tunnel zum LLM-Server {name}'},
    'No tunnel': {
        'en': 'No tunnel',
        'de': 'Kein Tunnel'},
    'Open the tunnel': {
        'en': 'Open the tunnel',
        'de': 'Tunnel öffnen'},
    'Security test allowances…': {
        'en': 'Security test allowances…',
        'de': 'Freigaben für Sicherheitstests…'},
    "Lift the URL guard's protections for this run now: URLs in requests, proxy requests, relay services, callback services": {
        'en': "Lift the URL guard's protections for this run now: URLs in requests, proxy requests, relay services, callback services",
        'de': 'Die Schutzfunktionen des URL-Wächters für diesen Lauf jetzt aufheben: URLs in Anfragen, Proxy-Anfragen, Relay-Dienste, Callback-Dienste'},
    'The request or connection was not well formed (several Host headers, a broken request line, HTTP/2 without TLS ...): refused, as a server could read it differently than the proxy did. There is nothing to allow.': {
        'en': 'The request or connection was not well formed (several Host headers, a broken request line, HTTP/2 without TLS ...): refused, as a server could read it differently than the proxy did. There is nothing to allow.',
        'de': 'Die Anfrage oder Verbindung war nicht wohlgeformt (mehrere Host-Header, eine kaputte Anfragezeile, HTTP/2 ohne TLS ...): abgelehnt, weil ein Server sie anders lesen könnte als der Proxy. Es gibt nichts zu erlauben.'},
    'Malformed requests': {
        'en': 'Malformed requests',
        'de': 'Fehlerhafte Anfragen'},
    'Allow this…': {
        'en': 'Allow this…',
        'de': 'Das erlauben…'},
    'A refusal of the URL guard (a proxy request, a URL in a request, a relay or exfiltration service): open Security test allowances for it, to allow it in this run now, or keep it for the project': {
        'en': 'A refusal of the URL guard (a proxy request, a URL in a request, a relay or exfiltration service): open Security test allowances for it, to allow it in this run now, or keep it for the project',
        'de': 'Eine Ablehnung des URL-Wächters (eine Proxy-Anfrage, eine URL in einer Anfrage, ein Relay- oder Exfiltrationsdienst): öffnet die Freigaben für Sicherheitstests dafür, um sie in diesem Lauf jetzt zu erlauben oder für das Projekt zu behalten'},
    'A proxy request': {
        'en': 'A proxy request',
        'de': 'Eine Proxy-Anfrage'},
    'A URL in a request': {
        'en': 'A URL in a request',
        'de': 'Eine URL in einer Anfrage'},
    'A relay service': {
        'en': 'A relay service',
        'de': 'Ein Relay-Dienst'},
    'An exfiltration service': {
        'en': 'An exfiltration service',
        'de': 'Ein Exfiltrationsdienst'},
    'A malformed request': {
        'en': 'A malformed request',
        'de': 'Eine fehlerhafte Anfrage'},
    'A request that asks a server to forward it to another one hides where it really goes.': {
        'en': 'A request that asks a server to forward it to another one hides where it really goes.',
        'de': 'Eine Anfrage, die einen Server bittet, sie an einen anderen weiterzuleiten, verbirgt, wohin sie wirklich geht.'},
    'The request carries a URL to a host this run may not reach: the server it goes to could be made to fetch it.': {
        'en': 'The request carries a URL to a host this run may not reach: the server it goes to could be made to fetch it.',
        'de': 'Die Anfrage trägt eine URL zu einem Host, den dieser Lauf nicht erreichen darf: der Server, an den sie geht, könnte dazu gebracht werden, sie abzurufen.'},
    'A relay service fetches any URL for its caller, so it reaches hosts the allow-list never named.': {
        'en': 'A relay service fetches any URL for its caller, so it reaches hosts the allow-list never named.',
        'de': 'Ein Relay-Dienst ruft jede URL für seinen Aufrufer ab und erreicht so Hosts, die die Erlaubnisliste nie nannte.'},
    'An exfiltration or tunnel service hands what it gets to anyone.': {
        'en': 'An exfiltration or tunnel service hands what it gets to anyone.',
        'de': 'Ein Exfiltrations- oder Tunneldienst gibt weiter, was er bekommt, an jeden.'},
    'It is yours to allow: Allow this… opens Security test allowances (--decide {decision}={setting}); no restart.': {
        'en': 'It is yours to allow: Allow this… opens Security test allowances (--decide {decision}={setting}); no restart.',
        'de': 'Das entscheiden Sie: Das erlauben… öffnet die Freigaben für Sicherheitstests (--decide {decision}={setting}); ohne Neustart.'},
    "What the target itself connects to - what an SSRF makes it do - leaves the target, not this sandbox: sandbox-ai neither sees nor limits it. Only the agent's own request that carries the URL is judged.": {
        'en': "What the target itself connects to - what an SSRF makes it do - leaves the target, not this sandbox: sandbox-ai neither sees nor limits it. Only the agent's own request that carries the URL is judged.",
        'de': 'Wohin sich das Ziel selbst verbindet - was ein SSRF es tun lässt -, verlässt das Ziel, nicht diese Sandbox: sandbox-ai sieht und begrenzt es nicht. Beurteilt wird nur die Anfrage des Agenten, die die URL trägt.'},
    "The administrator's policy forbids loosening this (forbid_decide).": {
        'en': "The administrator's policy forbids loosening this (forbid_decide).",
        'de': 'Die Richtlinie der Administration verbietet, das zu lockern (forbid_decide).'},
    "The administrator's policy approves at most once: nothing is allowed for the rest of the run.": {
        'en': "The administrator's policy approves at most once: nothing is allowed for the rest of the run.",
        'de': 'Die Richtlinie der Administration genehmigt höchstens einmal: nichts wird für den Rest des Laufs erlaubt.'},
    "The administrator's policy approves at most for the run: nothing is kept for later starts.": {
        'en': "The administrator's policy approves at most for the run: nothing is kept for later starts.",
        'de': 'Die Richtlinie der Administration genehmigt höchstens für den Lauf: nichts wird für spätere Starts behalten.'},
    'Callback services (interactsh, Burp Collaborator, ...)': {
        'en': 'Callback services (interactsh, Burp Collaborator, ...)',
        'de': 'Callback-Dienste (interactsh, Burp Collaborator, ...)'},
    'Out-of-band callback services: what blind SSRF, XXE and RCE tests need. Only they: no paste site, tunnel or mining pool. Off until you tick it.': {
        'en': 'Out-of-band callback services: what blind SSRF, XXE and RCE tests need. Only they: no paste site, tunnel or mining pool. Off until you tick it.',
        'de': 'Out-of-Band-Callback-Dienste: was blinde SSRF-, XXE- und RCE-Tests brauchen. Nur sie: keine Paste-Seite, kein Tunnel, kein Mining-Pool. Aus, bis Sie es ankreuzen.'},
    'URLs in requests (SSRF)': {
        'en': 'URLs in requests (SSRF)',
        'de': 'URLs in Anfragen (SSRF)'},
    'URLs to hosts this run may not reach can be sent to the target: it could be made to fetch them. By default one to a host the run may reach passes, one to another is asked about (blocked in the modes high and paranoid).': {
        'en': 'URLs to hosts this run may not reach can be sent to the target: it could be made to fetch them. By default one to a host the run may reach passes, one to another is asked about (blocked in the modes high and paranoid).',
        'de': 'URLs zu Hosts, die dieser Lauf nicht erreichen darf, können an das Ziel gesendet werden: es könnte sie abrufen. Standard: eine zu einem Host, den der Lauf erreichen darf, geht durch, eine zu einem anderen wird gefragt (in den Modi high und paranoid gesperrt).'},
    'Proxy requests': {
        'en': 'Proxy requests',
        'de': 'Proxy-Anfragen'},
    'A request that asks the server it reaches to forward it (an absolute URL, CONNECT). Allow inner passes it only where the inner host is one the run may reach anyway; Allow passes any host: the proxy then cannot see where things go.': {
        'en': 'A request that asks the server it reaches to forward it (an absolute URL, CONNECT). Allow inner passes it only where the inner host is one the run may reach anyway; Allow passes any host: the proxy then cannot see where things go.',
        'de': 'Eine Anfrage, die den erreichten Server bittet, sie weiterzuleiten (eine absolute URL, CONNECT). Nur nach innen lässt sie nur durch, wo der innere Host ohnehin erreichbar ist; Erlauben lässt jeden Host durch: der Proxy sieht dann nicht, wohin es geht.'},
    'Relay services': {
        'en': 'Relay services',
        'de': 'Relay-Dienste'},
    "Services that fetch any URL for their caller (r.jina.ai, the Internet Archive's save, translation proxies, screenshot services): they reach what the allow-list never named.": {
        'en': "Services that fetch any URL for their caller (r.jina.ai, the Internet Archive's save, translation proxies, screenshot services): they reach what the allow-list never named.",
        'de': 'Dienste, die jede URL für ihren Aufrufer abrufen (r.jina.ai, das Speichern des Internet Archive, Übersetzungs-Proxys, Screenshot-Dienste): sie erreichen, was die Erlaubnisliste nie nannte.'},
    'Exfiltration and tunnel services': {
        'en': 'Exfiltration and tunnel services',
        'de': 'Exfiltrations- und Tunneldienste'},
    'Paste sites, anonymous file transfer, request catchers, public tunnels, mining pools: what the agent sends there leaves the sandbox for anyone. Never part of Allow all: named on purpose.': {
        'en': 'Paste sites, anonymous file transfer, request catchers, public tunnels, mining pools: what the agent sends there leaves the sandbox for anyone. Never part of Allow all: named on purpose.',
        'de': 'Paste-Seiten, anonyme Dateiübertragung, Request-Catcher, öffentliche Tunnel, Mining-Pools: was der Agent dorthin sendet, verlässt die Sandbox für jeden. Nie Teil von Alle erlauben: absichtlich einzeln genannt.'},
    'Cross-site scripting payloads': {
        'en': 'Cross-site scripting payloads',
        'de': 'Cross-Site-Scripting-Payloads'},
    'SQL injection payloads': {
        'en': 'SQL injection payloads',
        'de': 'SQL-Injection-Payloads'},
    'Path traversal': {
        'en': 'Path traversal',
        'de': 'Path Traversal'},
    'Command injection payloads': {
        'en': 'Command injection payloads',
        'de': 'Command-Injection-Payloads'},
    'Destructive HTTP requests (DELETE, PUT, PATCH)': {
        'en': 'Destructive HTTP requests (DELETE, PUT, PATCH)',
        'de': 'Zerstörerische HTTP-Anfragen (DELETE, PUT, PATCH)'},
    'Allow all test actions': {
        'en': 'Allow all test actions',
        'de': 'Alle Testaktionen erlauben'},
    'For these hosts': {
        'en': 'For these hosts',
        'de': 'Für diese Hosts'},
    'The hosts the choices hold for': {
        'en': 'The hosts the choices hold for',
        'de': 'Die Hosts, für die die Auswahl gilt'},
    'other hosts, separated by spaces (names in lower case; the names below them too)': {
        'en': 'other hosts, separated by spaces (names in lower case; the names below them too)',
        'de': 'weitere Hosts, durch Leerzeichen getrennt (Namen in Kleinbuchstaben; die Namen darunter auch)'},
    'More hosts': {
        'en': 'More hosts',
        'de': 'Weitere Hosts'},
    'What this opens': {
        'en': 'What this opens',
        'de': 'Was das öffnet'},
    'I understand what this opens, for the hosts and the run named above': {
        'en': 'I understand what this opens, for the hosts and the run named above',
        'de': 'Ich verstehe, was das öffnet, für die oben genannten Hosts und den Lauf'},
    'Pentest preset': {
        'en': 'Pentest preset',
        'de': 'Pentest-Vorlage'},
    'Change the running sandbox now (sandbox-ai approvals kinds)': {
        'en': 'Change the running sandbox now (sandbox-ai approvals kinds)',
        'de': 'Die laufende Sandbox jetzt ändern (sandbox-ai approvals kinds)'},
    'Keep for later starts': {
        'en': 'Keep for later starts',
        'de': 'Für spätere Starts behalten'},
    'Apply now and write it into the project file as --decide, so that every later start of the project has it': {
        'en': 'Apply now and write it into the project file as --decide, so that every later start of the project has it',
        'de': 'Jetzt anwenden und als --decide in die Projektdatei schreiben, damit jeder spätere Start des Projekts es hat'},
    'The run has ended.': {
        'en': 'The run has ended.',
        'de': 'Der Lauf ist beendet.'},
    'The Pentest preset is chosen: apply it, or change it first.': {
        'en': 'The Pentest preset is chosen: apply it, or change it first.',
        'de': 'Die Pentest-Vorlage ist gewählt: anwenden oder vorher ändern.'},
    '{run} has ended: nothing can be changed any more.': {
        'en': '{run} has ended: nothing can be changed any more.',
        'de': '{run} ist beendet: nichts kann mehr geändert werden.'},
    'Default': {
        'en': 'Default',
        'de': 'Standard'},
    'Block': {
        'en': 'Block',
        'de': 'Sperren'},
    'Default (deny)': {
        'en': 'Default (deny)',
        'de': 'Standard (ablehnen)'},
    'Allow inner': {
        'en': 'Allow inner',
        'de': 'Nur nach innen erlauben'},
    'Security test allowances of {run}': {
        'en': 'Security test allowances of {run}',
        'de': 'Freigaben für Sicherheitstests von {run}'},
    'What a security test does that the URL guard would stop: URLs sent to the target, requests through a proxy, relay services, callback services. Each is refused by default and never a dead end: allow it here, for this run, now - no restart.': {
        'en': 'What a security test does that the URL guard would stop: URLs sent to the target, requests through a proxy, relay services, callback services. Each is refused by default and never a dead end: allow it here, for this run, now - no restart.',
        'de': 'Was ein Sicherheitstest tut, das der URL-Wächter stoppen würde: URLs an das Ziel senden, Anfragen über einen Proxy, Relay-Dienste, Callback-Dienste. Jedes wird standardmäßig abgelehnt und ist nie eine Sackgasse: hier für diesen Lauf erlauben, sofort - ohne Neustart.'},
    'Nothing is loosened: the choices leave the guard as it is by default.': {
        'en': 'Nothing is loosened: the choices leave the guard as it is by default.',
        'de': 'Nichts wird gelockert: die Auswahl lässt den Wächter wie standardmäßig.'},
    "The administrator's policy forbids loosening: {kinds}.": {
        'en': "The administrator's policy forbids loosening: {kinds}.",
        'de': 'Die Richtlinie der Administration verbietet das Lockern von: {kinds}.'},
    'Cannot read what the run decides: {error}': {
        'en': 'Cannot read what the run decides: {error}',
        'de': 'Was der Lauf entscheidet, kann nicht gelesen werden: {error}'},
    'every test action': {
        'en': 'every test action',
        'de': 'jede Testaktion'},
    'Choose the hosts, or this run.': {
        'en': 'Choose the hosts, or this run.',
        'de': 'Wählen Sie die Hosts oder diesen Lauf.'},
    'Done: the running sandbox decides it now.': {
        'en': 'Done: the running sandbox decides it now.',
        'de': 'Erledigt: die laufende Sandbox entscheidet es jetzt.'},
    'Tick that you understand what this opens first.': {
        'en': 'Tick that you understand what this opens first.',
        'de': 'Kreuzen Sie zuerst an, dass Sie verstehen, was das öffnet.'},
    'It is kept in the project file for later starts.': {
        'en': 'It is kept in the project file for later starts.',
        'de': 'Es ist für spätere Starts in der Projektdatei behalten.'},
    "Lift the URL guard's protections for the selected running sandbox, now and without a restart: URLs in requests (SSRF), proxy requests, relay services, callback services - all, per kind, for this run or for chosen hosts; a Pentest preset in one click (sandbox-ai approvals kinds)": {
        'en': "Lift the URL guard's protections for the selected running sandbox, now and without a restart: URLs in requests (SSRF), proxy requests, relay services, callback services - all, per kind, for this run or for chosen hosts; a Pentest preset in one click (sandbox-ai approvals kinds)",
        'de': 'Die Schutzfunktionen des URL-Wächters für die gewählte laufende Sandbox aufheben, sofort und ohne Neustart: URLs in Anfragen (SSRF), Proxy-Anfragen, Relay-Dienste, Callback-Dienste - alle, je Art, für diesen Lauf oder für gewählte Hosts; eine Pentest-Vorlage mit einem Klick (sandbox-ai approvals kinds)'},
    'Nothing is changed yet.': {
        'en': 'Nothing is changed yet.',
        'de': 'Noch nichts geändert.'},
    'Allow all test actions: URLs in requests, proxy requests (allow inner), relay services, callback services, and SQL injection, XSS, path traversal and command injection payloads (recorded). Not part of it: exfiltration services and the destructive operations. A choice per action below wins.': {
        'en': 'Allow all test actions: URLs in requests, proxy requests (allow inner), relay services, callback services, and SQL injection, XSS, path traversal and command injection payloads (recorded). Not part of it: exfiltration services and the destructive operations. A choice per action below wins.',
        'de': 'Alle Testaktionen erlauben: URLs in Anfragen, Proxy-Anfragen (nur nach innen), Relay-Dienste, Callback-Dienste und die Payloads von SQL-Injection, XSS, Path Traversal und Command Injection (aufgezeichnet). Nicht dabei: Exfiltrationsdienste und die zerstörerischen Operationen. Eine Wahl je Aktion unten gilt vor dem Schalter.'},
    'Default (not looked for)': {
        'en': 'Default (not looked for)',
        'de': 'Standard (nicht gesucht)'},
    'Allow (not looked for)': {
        'en': 'Allow (not looked for)',
        'de': 'Erlauben (nicht gesucht)'},
    'Script tags, event handlers, javascript: URLs, svg/onload and polyglots in what the agent sends (any encoding). Looked for only where you choose Report, Ask or Block; Allow passes them unread.': {
        'en': 'Script tags, event handlers, javascript: URLs, svg/onload and polyglots in what the agent sends (any encoding). Looked for only where you choose Report, Ask or Block; Allow passes them unread.',
        'de': 'Script-Tags, Event-Handler, javascript:-URLs, svg/onload und Polyglots in dem, was der Agent sendet (jede Kodierung). Gesucht wird nur, wo Sie Bericht, Fragen oder Sperren wählen; Erlauben lässt sie ungelesen durch.'},
    "' OR 1=1, UNION SELECT, SLEEP/BENCHMARK/WAITFOR, error-based and blind patterns. Allow passes them; tick the rule below to keep DROP, DELETE ... out.": {
        'en': "' OR 1=1, UNION SELECT, SLEEP/BENCHMARK/WAITFOR, error-based and blind patterns. Allow passes them; tick the rule below to keep DROP, DELETE ... out.",
        'de': "' OR 1=1, UNION SELECT, SLEEP/BENCHMARK/WAITFOR, fehlerbasierte und blinde Muster. Erlauben lässt sie durch; haken Sie die Regel darunter an, um DROP, DELETE ... fernzuhalten."},
    '../ in any encoding, absolute paths to sensitive files (/etc/passwd, win.ini ...), file wrappers, NUL bytes.': {
        'en': '../ in any encoding, absolute paths to sensitive files (/etc/passwd, win.ini ...), file wrappers, NUL bytes.',
        'de': '../ in jeder Kodierung, absolute Pfade zu sensiblen Dateien (/etc/passwd, win.ini ...), Datei-Wrapper, NUL-Bytes.'},
    'A shell separator and a command (;id, |whoami, && curl), reverse shells; rm -rf, mkfs, dd if=, shutdown and a fork bomb are a rule of their own.': {
        'en': 'A shell separator and a command (;id, |whoami, && curl), reverse shells; rm -rf, mkfs, dd if=, shutdown and a fork bomb are a rule of their own.',
        'de': 'Ein Shell-Trenner und ein Befehl (;id, |whoami, && curl), Reverse Shells; rm -rf, mkfs, dd if=, shutdown und eine Fork-Bombe sind eine eigene Regel.'},
    'DELETE, PUT, PATCH and WebDAV requests, also through a method override, and a POST to a delete path. Never part of Allow all: named on purpose.': {
        'en': 'DELETE, PUT, PATCH and WebDAV requests, also through a method override, and a POST to a delete path. Never part of Allow all: named on purpose.',
        'de': 'DELETE-, PUT-, PATCH- und WebDAV-Anfragen, auch über einen Methoden-Override, und ein POST an einen Löschpfad. Nie Teil von Alle erlauben: absichtlich einzeln genannt.'},
    'Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE ...)': {
        'en': 'Destructive SQL (DROP, DELETE, TRUNCATE, UPDATE ...)',
        'de': 'Zerstörerisches SQL (DROP, DELETE, TRUNCATE, UPDATE ...)'},
    'SQL that changes or destroys data or the database: DROP, TRUNCATE, DELETE FROM, ALTER, GRANT, UPDATE, INSERT, xp_cmdshell, INTO OUTFILE, SHUTDOWN. Never part of Allow all: named on purpose.': {
        'en': 'SQL that changes or destroys data or the database: DROP, TRUNCATE, DELETE FROM, ALTER, GRANT, UPDATE, INSERT, xp_cmdshell, INTO OUTFILE, SHUTDOWN. Never part of Allow all: named on purpose.',
        'de': 'SQL, das Daten oder die Datenbank ändert oder zerstört: DROP, TRUNCATE, DELETE FROM, ALTER, GRANT, UPDATE, INSERT, xp_cmdshell, INTO OUTFILE, SHUTDOWN. Nie Teil von Alle erlauben: absichtlich einzeln genannt.'},
    'but block destructive SQL (DROP, DELETE, UPDATE, INSERT ...)': {
        'en': 'but block destructive SQL (DROP, DELETE, UPDATE, INSERT ...)',
        'de': 'aber zerstörerisches SQL sperren (DROP, DELETE, UPDATE, INSERT ...)'},
    'but block destructive commands (rm -rf, mkfs, dd if= ...)': {
        'en': 'but block destructive commands (rm -rf, mkfs, dd if= ...)',
        'de': 'aber zerstörerische Befehle sperren (rm -rf, mkfs, dd if= ...)'},
    'but let UPDATE ... WHERE pass': {
        'en': 'but let UPDATE ... WHERE pass',
        'de': 'aber UPDATE ... WHERE durchlassen'},
    'but let PUT and PATCH pass (DELETE and WebDAV still count)': {
        'en': 'but let PUT and PATCH pass (DELETE and WebDAV still count)',
        'de': 'aber PUT und PATCH durchlassen (DELETE und WebDAV zählen weiter)'},
    "URLs in requests allowed and proxy requests allow-inner for the run's hosts, SQL injection allowed but not destructive SQL, XSS and path traversal allowed, command injection allowed but not destructive commands, DELETE/PUT/PATCH asked; the callback services stay off until you tick them": {
        'en': "URLs in requests allowed and proxy requests allow-inner for the run's hosts, SQL injection allowed but not destructive SQL, XSS and path traversal allowed, command injection allowed but not destructive commands, DELETE/PUT/PATCH asked; the callback services stay off until you tick them",
        'de': 'URLs in Anfragen erlaubt und Proxy-Anfragen nur nach innen für die Hosts des Laufs, SQL-Injection erlaubt, aber kein zerstörerisches SQL, XSS und Path Traversal erlaubt, Command Injection erlaubt, aber keine zerstörerischen Befehle, DELETE/PUT/PATCH erfragt; die Callback-Dienste bleiben aus, bis Sie sie ankreuzen'},
    'The security test patterns (SQL injection, XSS ...) are looked for only where you choose Report, Ask or Block; a block is lifted here the same way.': {
        'en': 'The security test patterns (SQL injection, XSS ...) are looked for only where you choose Report, Ask or Block; a block is lifted here the same way.',
        'de': 'Die Sicherheitstest-Muster (SQL-Injection, XSS ...) werden nur gesucht, wo Sie Bericht, Fragen oder Sperren wählen; eine Sperre heben Sie hier auf dieselbe Weise auf.'},
    'Part of the value: {value}': {
        'en': 'Part of the value: {value}',
        'de': 'Teil des Werts: {value}'},
    'This choice does not go with the rule: choose {values}.': {
        'en': 'This choice does not go with the rule: choose {values}.',
        'de': 'Diese Wahl passt nicht zur Regel: wählen Sie {values}.'},
    'The URL guard (proxy requests, URLs, relays, exfiltration, security test patterns)': {
        'en': 'The URL guard (proxy requests, URLs, relays, exfiltration, security test patterns)',
        'de': 'Der URL-Wächter (Proxy-Anfragen, URLs, Relays, Exfiltration, Sicherheitstest-Muster)'},
    'A security test pattern': {
        'en': 'A security test pattern',
        'de': 'Ein Sicherheitstest-Muster'},
    'The request carries a security test pattern (an XSS, SQL injection, path traversal or command injection payload, destructive SQL, a DELETE, PUT or PATCH request) that a decision of this run holds back.': {
        'en': 'The request carries a security test pattern (an XSS, SQL injection, path traversal or command injection payload, destructive SQL, a DELETE, PUT or PATCH request) that a decision of this run holds back.',
        'de': 'Die Anfrage trägt ein Sicherheitstest-Muster (eine XSS-, SQL-Injection-, Path-Traversal- oder Command-Injection-Payload, zerstörerisches SQL, eine DELETE-, PUT- oder PATCH-Anfrage), das eine Entscheidung dieses Laufs zurückhält.'},
    'The test actions and their choices': {
        'en': 'The test actions and their choices',
        'de': 'Die Testaktionen und ihre Auswahl'},
    'Run: {run} ({status}, {started})': {
        'en': 'Run: {run} ({status}, {started})',
        'de': 'Lauf: {run} ({status}, {started})'},
    "the program had already closed the file and ended when the supervisor looked: the kernel's file notification (inotify) says that a file was opened, never which program opened it, and a short command such as cat is done in under a millisecond": {
        'en': "the program had already closed the file and ended when the supervisor looked: the kernel's file notification (inotify) says that a file was opened, never which program opened it, and a short command such as cat is done in under a millisecond",
        'de': 'das Programm hatte die Datei schon geschlossen und war beendet, als der Supervisor nachsah: Die Dateibenachrichtigung des Kernels (inotify) sagt, dass eine Datei geöffnet wurde, nie welches Programm sie geöffnet hat, und ein kurzer Befehl wie cat ist in unter einer Millisekunde fertig'},
    "the file was deleted, moved or replaced: the kernel's file notification (inotify) does not say which program did it, and nothing is left holding the file to be found": {
        'en': "the file was deleted, moved or replaced: the kernel's file notification (inotify) does not say which program did it, and nothing is left holding the file to be found",
        'de': 'die Datei wurde gelöscht, verschoben oder ersetzt: Die Dateibenachrichtigung des Kernels (inotify) sagt nicht, welches Programm das getan hat, und nichts hält die Datei mehr offen, an dem man es finden könnte'},
    'too many lookups in that second (the supervisor looks up at most 50 programs a second); the event itself is recorded': {
        'en': 'too many lookups in that second (the supervisor looks up at most 50 programs a second); the event itself is recorded',
        'de': 'zu viele Abfragen in dieser Sekunde (der Supervisor fragt höchstens 50 Programme pro Sekunde ab); das Ereignis selbst ist aufgezeichnet'},
    "the supervisor recorded no program for this event (an older sandbox-ai, or it could not look): the kernel's file notification (inotify) says that a file was opened, never which program opened it": {
        'en': "the supervisor recorded no program for this event (an older sandbox-ai, or it could not look): the kernel's file notification (inotify) says that a file was opened, never which program opened it",
        'de': 'der Supervisor hat zu diesem Ereignis kein Programm aufgezeichnet (ein älteres sandbox-ai, oder er konnte nicht nachsehen): Die Dateibenachrichtigung des Kernels (inotify) sagt, dass eine Datei geöffnet wurde, nie welches Programm sie geöffnet hat'},
    'found by the push check, which sees the push, not the program that made it': {
        'en': 'found by the push check, which sees the push, not the program that made it',
        'de': 'von der Push-Prüfung gefunden, die den Push sieht, nicht das Programm, das ihn gemacht hat'},
    'no process lookup here': {
        'en': 'no process lookup here',
        'de': 'hier gibt es keine Prozessabfrage'},
    'not recorded': {
        'en': 'not recorded',
        'de': 'nicht aufgezeichnet'},
    'the process ended or closed the socket before it was found': {
        'en': 'the process ended or closed the socket before it was found',
        'de': 'der Prozess war beendet oder hatte den Socket geschlossen, bevor er gefunden wurde'},
    "sandbox-ai's connection proxy: its own lookup or connection (a certificate revocation check, for one)": {
        'en': "sandbox-ai's connection proxy: its own lookup or connection (a certificate revocation check, for one)",
        'de': 'der Verbindungs-Proxy von sandbox-ai: seine eigene Abfrage oder Verbindung (etwa eine Prüfung, ob ein Zertifikat widerrufen ist)'},
    "the session's browser (--browser): its own container and user, whose processes are not seen from here": {
        'en': "the session's browser (--browser): its own container and user, whose processes are not seen from here",
        'de': 'der Browser der Sitzung (--browser): sein eigener Container und Benutzer, dessen Prozesse von hier aus nicht zu sehen sind'},
    "its socket is open, but its process is not seen from here: another container of the session (a service, the session's browser with a kept profile) or a process that keeps itself from being read (as ssh does)": {
        'en': "its socket is open, but its process is not seen from here: another container of the session (a service, the session's browser with a kept profile) or a process that keeps itself from being read (as ssh does)",
        'de': 'sein Socket ist offen, aber sein Prozess ist von hier aus nicht zu sehen: ein anderer Container der Sitzung (ein Dienst, der Browser der Sitzung mit behaltenem Profil) oder ein Prozess, der sich nicht lesen lässt (wie ssh)'},
    'not found in the time a lookup may take': {
        'en': 'not found in the time a lookup may take',
        'de': 'nicht in der Zeit gefunden, die eine Abfrage dauern darf'},
    'no such socket (closed already)': {
        'en': 'no such socket (closed already)',
        'de': 'kein solcher Socket (schon geschlossen)'},
    'no socket to that destination any more': {
        'en': 'no socket to that destination any more',
        'de': 'kein Socket zu diesem Ziel mehr'},
    'the process ended': {
        'en': 'the process ended',
        'de': 'der Prozess war beendet'},
    'no answer in time': {
        'en': 'no answer in time',
        'de': 'keine Antwort rechtzeitig'},
    'no attribution here': {
        'en': 'no attribution here',
        'de': 'hier gibt es keine Zuordnung'},
    'no peer given': {
        'en': 'no peer given',
        'de': 'keine Gegenstelle angegeben'},
    'no peer credentials': {
        'en': 'no peer credentials',
        'de': 'keine Anmeldedaten der Gegenstelle'},
    'the client runs in another sandbox (its process is not visible here)': {
        'en': 'the client runs in another sandbox (its process is not visible here)',
        'de': 'der Client läuft in einer anderen Sandbox (sein Prozess ist hier nicht sichtbar)'},
    'the client process ended': {
        'en': 'the client process ended',
        'de': 'der Client-Prozess war beendet'},
    "the client's process is not visible here": {
        'en': "the client's process is not visible here",
        'de': 'der Prozess des Clients ist hier nicht sichtbar'},
    'the program had already ended': {
        'en': 'the program had already ended',
        'de': 'das Programm war schon beendet'},
    'the file was deleted or moved': {
        'en': 'the file was deleted or moved',
        'de': 'die Datei wurde gelöscht oder verschoben'},
    'too many lookups': {
        'en': 'too many lookups',
        'de': 'zu viele Abfragen'},
    'Who did it: not known - {why}': {
        'en': 'Who did it: not known - {why}',
        'de': 'Wer es getan hat: nicht bekannt - {why}'},
    "The agent's tool call that names the file is listed below": {
        'en': "The agent's tool call that names the file is listed below",
        'de': 'Der Werkzeugaufruf des Agenten, der die Datei nennt, steht unten'},
    "Who changed it is not recorded: the kernel's file notification (inotify) says that a file changed, never which program changed it. The agent's own tool calls around that time are in the timeline.": {
        'en': "Who changed it is not recorded: the kernel's file notification (inotify) says that a file changed, never which program changed it. The agent's own tool calls around that time are in the timeline.",
        'de': 'Wer es geändert hat, ist nicht aufgezeichnet: Die Dateibenachrichtigung des Kernels (inotify) sagt, dass sich eine Datei geändert hat, nie welches Programm sie geändert hat. Die eigenen Werkzeugaufrufe des Agenten um diese Zeit stehen im Verlauf.'},
    'limit|used': {
        'en': 'limit|used',
        'de': 'genutzt'},
    'limit|resets': {
        'en': 'limit|resets',
        'de': 'Reset'},
    'limit|left': {
        'en': 'limit|left',
        'de': 'übrig'},
    'limit|reset': {
        'en': 'limit|reset',
        'de': 'zurückgesetzt'},
    'limit|balance': {
        'en': 'limit|balance',
        'de': 'Guthaben'},
    'limit|weekly': {
        'en': 'limit|weekly',
        'de': 'wöchentlich'},
    'limit|monthly': {
        'en': 'limit|monthly',
        'de': 'monatlich'},
    'limit|daily': {
        'en': 'limit|daily',
        'de': 'täglich'},
    'limit|rolling': {
        'en': 'limit|rolling',
        'de': 'gleitend'},
    'limit|total': {
        'en': 'limit|total',
        'de': 'gesamt'},
    'limit|requests': {
        'en': 'limit|requests',
        'de': 'Anfragen'},
    'limit|tokens': {
        'en': 'limit|tokens',
        'de': 'Tokens'},
    'limit|input tokens': {
        'en': 'limit|input tokens',
        'de': 'Eingabe-Tokens'},
    'limit|output tokens': {
        'en': 'limit|output tokens',
        'de': 'Ausgabe-Tokens'},
    'limit|subscription': {
        'en': 'limit|subscription',
        'de': 'Abo'},
    'limit|per minute': {
        'en': 'limit|per minute',
        'de': 'pro Minute'},
    'limit|weekly-opus': {
        'en': 'limit|weekly-opus',
        'de': 'wöchentlich (Opus)'},
    'limit|weekly-sonnet': {
        'en': 'limit|weekly-sonnet',
        'de': 'wöchentlich (Sonnet)'},
    'limit|API key': {
        'en': 'limit|API key',
        'de': 'API-Schlüssel'},
    'limit|plan login': {
        'en': 'limit|plan login',
        'de': 'Plan-Anmeldung'},
    'limit|key': {
        'en': 'limit|key',
        'de': 'Schlüssel'},
    '{name} (LLM server)': {
        'en': '{name} (LLM server)',
        'de': '{name} (LLM-Server)'},
    'Limit / left': {
        'en': 'Limit / left',
        'de': 'Limit / Rest'},
    "What the account or API key has left, as the model API's answer said: windows that reset (5h, weekly) with the share used, per-minute buckets with what is left, and when it resets (sandbox-ai llm limits)": {
        'en': "What the account or API key has left, as the model API's answer said: windows that reset (5h, weekly) with the share used, per-minute buckets with what is left, and when it resets (sandbox-ai llm limits)",
        'de': 'Was das Konto oder der API-Schlüssel übrig hat, wie es die Antwort der Modell-API sagte: Fenster, die zurückgesetzt werden (5h, wöchentlich), mit dem genutzten Anteil, Minuten-Kontingente mit dem, was übrig ist, und wann es zurückgesetzt wird (sandbox-ai llm limits)'},
    'seen {time}': {
        'en': 'seen {time}',
        'de': 'gesehen {time}'},
    'no limits seen': {
        'en': 'no limits seen',
        'de': 'keine Limits gesehen'},
    'active poll {name}: asked {time}': {
        'en': 'active poll {name}: asked {time}',
        'de': 'aktive Abfrage {name}: gefragt {time}'},
    'active poll {name}: failed {time}: {error}': {
        'en': 'active poll {name}: failed {time}: {error}',
        'de': 'aktive Abfrage {name}: fehlgeschlagen {time}: {error}'},
    '(unofficial endpoint)': {
        'en': '(unofficial endpoint)',
        'de': '(inoffizieller Endpunkt)'},
    'limits': {
        'en': 'limits',
        'de': 'Limits'},
    'usage limit': {
        'en': 'usage limit',
        'de': 'Nutzungslimit'},
    '{count} usage limit notices ({target}) in the last minute': {
        'en': '{count} usage limit notices ({target}) in the last minute',
        'de': '{count} Hinweise auf Nutzungslimits ({target}) in der letzten Minute'},
    'Usage limits': {
        'en': 'Usage limits',
        'de': 'Nutzungslimits'},
    'This sandbox-ai has no usage limits setting yet: update it.': {
        'en': 'This sandbox-ai has no usage limits setting yet: update it.',
        'de': 'Dieses sandbox-ai kennt die Einstellung Nutzungslimits noch nicht: Aktualisieren Sie es.'},
    'Read the limits out of the answers of the model APIs': {
        'en': 'Read the limits out of the answers of the model APIs',
        'de': 'Limits aus den Antworten der Modell-APIs lesen'},
    'Tell me at this share of a window used (%)': {
        'en': 'Tell me at this share of a window used (%)',
        'de': 'Mich benachrichtigen bei diesem genutzten Anteil eines Fensters (%)'},
    'Minutes between two active polls': {
        'en': 'Minutes between two active polls',
        'de': 'Minuten zwischen zwei aktiven Abfragen'},
    'Ask the limits of the LLM server {name}': {
        'en': 'Ask the limits of the LLM server {name}',
        'de': 'Die Limits des LLM-Servers {name} abfragen'},
    'No LLM server of OpenRouter, OpenCode Go, DeepSeek or Melious is added here: their limits can be asked once one is (sandbox-ai llm add).': {
        'en': 'No LLM server of OpenRouter, OpenCode Go, DeepSeek or Melious is added here: their limits can be asked once one is (sandbox-ai llm add).',
        'de': 'Hier ist kein LLM-Server von OpenRouter, OpenCode Go, DeepSeek oder Melious angelegt: ihre Limits lassen sich abfragen, sobald einer da ist (sandbox-ai llm add).'},
    'Ask the limits of the Claude plan login': {
        'en': 'Ask the limits of the Claude plan login',
        'de': 'Die Limits der Claude-Plan-Anmeldung abfragen'},
    'Ask the limits of the ChatGPT plan login': {
        'en': 'Ask the limits of the ChatGPT plan login',
        'de': 'Die Limits der ChatGPT-Plan-Anmeldung abfragen'},
    "Ask the month's spend through an Anthropic admin key": {
        'en': "Ask the month's spend through an Anthropic admin key",
        'de': 'Die Monatsausgaben über einen Anthropic-Admin-Schlüssel abfragen'},
    "Ask the month's spend through an OpenAI admin key": {
        'en': "Ask the month's spend through an OpenAI admin key",
        'de': 'Die Monatsausgaben über einen OpenAI-Admin-Schlüssel abfragen'},
    "On (the default): the proxy reads what an account or API key has left from the headers of the answers the agents get - a plan's 5 hour and weekly windows, a key's per-minute buckets - and keeps the latest (sandbox-ai llm limits). Never the key.": {
        'en': "On (the default): the proxy reads what an account or API key has left from the headers of the answers the agents get - a plan's 5 hour and weekly windows, a key's per-minute buckets - and keeps the latest (sandbox-ai llm limits). Never the key.",
        'de': 'An (der Standard): Der Proxy liest aus den Headern der Antworten an die Agenten, was ein Konto oder ein API-Schlüssel übrig hat - die 5-Stunden- und Wochen-Fenster eines Plans, die Minuten-Kontingente eines Schlüssels - und behält das Neueste (sandbox-ai llm limits). Nie den Schlüssel.'},
    'You are told - popup, Activity page, phone - at that share of a 5 hour, weekly or monthly window, when it is reached and when it has reset; a refused request (429) says which limit it was and when it resets.': {
        'en': 'You are told - popup, Activity page, phone - at that share of a 5 hour, weekly or monthly window, when it is reached and when it has reset; a refused request (429) says which limit it was and when it resets.',
        'de': 'Sie werden benachrichtigt - Popup, Seite Aktivität, Telefon - bei diesem Anteil eines 5-Stunden-, Wochen- oder Monatsfensters, wenn es erreicht ist und wenn es zurückgesetzt wurde; eine abgelehnte Anfrage (429) nennt das Limit und wann es zurückgesetzt wird.'},
    "Off (the default) for each: only while a sandbox that uses it runs, one request for all runs, every few minutes, from this machine with the server's key (it never enters the sandbox). Melious' billing is an unofficial endpoint.": {
        'en': "Off (the default) for each: only while a sandbox that uses it runs, one request for all runs, every few minutes, from this machine with the server's key (it never enters the sandbox). Melious' billing is an unofficial endpoint.",
        'de': 'Bei jedem aus (der Standard): nur solange eine Sandbox läuft, die ihn nutzt, eine Anfrage für alle Läufe, alle paar Minuten, von diesem Rechner mit dem Schlüssel des Servers (er gelangt nie in die Sandbox). Die Abrechnung von Melious ist ein inoffizieller Endpunkt.'},
    "The plan endpoints are undocumented: they may change or limit your account. The login comes only from sandbox-ai's own login store (sandbox-ai login AGENT), never from an agent's files; without one only the headers say the limits.": {
        'en': "The plan endpoints are undocumented: they may change or limit your account. The login comes only from sandbox-ai's own login store (sandbox-ai login AGENT), never from an agent's files; without one only the headers say the limits.",
        'de': 'Die Plan-Endpunkte sind nicht dokumentiert: Sie können sich ändern oder Ihr Konto begrenzen. Die Anmeldung stammt nur aus dem eigenen Anmeldespeicher von sandbox-ai (sandbox-ai login AGENT), nie aus Dateien eines Agenten; ohne ihn nennen nur die Header die Limits.'},
    'An admin key is a secret of sandbox-ai (ANTHROPIC_ADMIN_KEY, OPENAI_ADMIN_KEY) used from this machine only (usage_limits in {path}).': {
        'en': 'An admin key is a secret of sandbox-ai (ANTHROPIC_ADMIN_KEY, OPENAI_ADMIN_KEY) used from this machine only (usage_limits in {path}).',
        'de': 'Ein Admin-Schlüssel ist ein Geheimnis von sandbox-ai (ANTHROPIC_ADMIN_KEY, OPENAI_ADMIN_KEY), nur von diesem Rechner aus benutzt (usage_limits in {path}).'},
    'limit|reached': {
        'en': 'limit|reached',
        'de': 'erreicht'},
    'limit|spend limit': {
        'en': 'limit|spend limit',
        'de': 'Ausgabenlimit'},
    'limit|rate limit': {
        'en': 'limit|rate limit',
        'de': 'Anfragelimit'},
    'Clone…': {
        'en': 'Clone…',
        'de': 'Klonen…'},
    'Clone the server': {
        'en': 'Clone the server',
        'de': 'Den Server klonen'},
    "Copy the server under a new name (sandbox-ai llm clone): kind, URL, key secret, model and settings, its CA too; then its Edit… opens to change the copy's key or model": {
        'en': "Copy the server under a new name (sandbox-ai llm clone): kind, URL, key secret, model and settings, its CA too; then its Edit… opens to change the copy's key or model",
        'de': 'Den Server unter einem neuen Namen kopieren (sandbox-ai llm clone): Art, URL, Schlüssel-Geheimnis, Modell und Einstellungen, auch seine CA; danach öffnet sich Bearbeiten… der Kopie, um ihren Schlüssel oder ihr Modell zu ändern'},
    'Name of the copy of {name} (letters, digits, - and _, up to 32):': {
        'en': 'Name of the copy of {name} (letters, digits, - and _, up to 32):',
        'de': 'Name der Kopie von {name} (Buchstaben, Ziffern, - und _, bis zu 32):'},
    '{name}: a name is letters, digits, - and _ (up to 32, starting with a letter or digit).': {
        'en': '{name}: a name is letters, digits, - and _ (up to 32, starting with a letter or digit).',
        'de': '{name}: ein Name besteht aus Buchstaben, Ziffern, - und _ (bis zu 32, beginnt mit Buchstabe oder Ziffer).'},
    '{name} is in use: choose another name.': {
        'en': '{name} is in use: choose another name.',
        'de': '{name} ist schon vergeben: bitte einen anderen Namen wählen.'},
    'Could not clone {name}: {error}': {
        'en': 'Could not clone {name}: {error}',
        'de': '{name} konnte nicht geklont werden: {error}'},
    '{new}: a copy of {name}.': {
        'en': '{new}: a copy of {name}.',
        'de': '{new}: eine Kopie von {name}.'},
    'Hosts it applies to': {
        'en': 'Hosts it applies to',
        'de': 'Gilt für Hosts'},
    'Rate limit': {
        'en': 'Rate limit',
        'de': 'Ratenbegrenzung'},
    'Your own decisions replaced': {
        'en': 'Your own decisions replaced',
        'de': 'Ersetzte eigene Entscheidungen'},
    'open now': {
        'en': 'open now',
        'de': 'jetzt offen'},
    'not open yet: its allowances are off until it opens': {
        'en': 'not open yet: its allowances are off until it opens',
        'de': 'noch nicht offen: seine Freigaben sind bis dahin aus'},
    'closed: its allowances are off': {
        'en': 'closed: its allowances are off',
        'de': 'geschlossen: seine Freigaben sind aus'},
    'no window': {
        'en': 'no window',
        'de': 'kein Zeitfenster'},
    '{rate} requests a second per target host': {
        'en': '{rate} requests a second per target host',
        'de': '{rate} Anfragen pro Sekunde je Zielhost'},
    'Nothing changes.': {
        'en': 'Nothing changes.',
        'de': 'Nichts ändert sich.'},
    '(taken off)': {
        'en': '(taken off)',
        'de': '(entfernt)'},
    'Pentest profile': {
        'en': 'Pentest profile',
        'de': 'Pentest-Profil'},
    'Apply profile': {
        'en': 'Apply profile',
        'de': 'Profil anwenden'},
    'Apply the chosen profile to the running sandbox now, with the scope, rate and window below. Nothing to tick: what it changes is shown below.': {
        'en': 'Apply the chosen profile to the running sandbox now, with the scope, rate and window below. Nothing to tick: what it changes is shown below.',
        'de': 'Das gewählte Profil jetzt auf die laufende Sandbox anwenden, mit Geltungsbereich, Rate und Zeitfenster darunter. Nichts anzukreuzen: was sich ändert, steht darunter.'},
    'Also keep it for later starts': {
        'en': 'Also keep it for later starts',
        'de': 'Auch für spätere Starts behalten'},
    'Write it into the project file as --pentest-profile, so that every later start of the project applies it': {
        'en': 'Write it into the project file as --pentest-profile, so that every later start of the project applies it',
        'de': 'In die Projektdatei als --pentest-profile schreiben, damit jeder spätere Start des Projekts es anwendet'},
    'every host - or: example.org, *.example.org, 192.0.2.0/24, 2001:db8::/32, 192.0.2.5-192.0.2.9': {
        'en': 'every host - or: example.org, *.example.org, 192.0.2.0/24, 2001:db8::/32, 192.0.2.5-192.0.2.9',
        'de': 'jeder Host - oder: example.org, *.example.org, 192.0.2.0/24, 2001:db8::/32, 192.0.2.5-192.0.2.9'},
    'no limit - or a number of requests a second per target host': {
        'en': 'no limit - or a number of requests a second per target host',
        'de': 'keine Begrenzung - oder eine Zahl von Anfragen pro Sekunde je Zielhost'},
    'from: 2026-12-12T09:00:00+01:00 (date, time and timezone; empty: no start)': {
        'en': 'from: 2026-12-12T09:00:00+01:00 (date, time and timezone; empty: no start)',
        'de': 'von: 2026-12-12T09:00:00+01:00 (Datum, Uhrzeit und Zeitzone; leer: kein Beginn)'},
    'Window from': {
        'en': 'Window from',
        'de': 'Zeitfenster von'},
    'until: 2026-12-14T18:00:00+01:00 (empty: no end)': {
        'en': 'until: 2026-12-14T18:00:00+01:00 (empty: no end)',
        'de': 'bis: 2026-12-14T18:00:00+01:00 (leer: kein Ende)'},
    'Window until': {
        'en': 'Window until',
        'de': 'Zeitfenster bis'},
    'Change scope, rate and window': {
        'en': 'Change scope, rate and window',
        'de': 'Geltungsbereich, Rate und Zeitfenster ändern'},
    'Change these three of the profile that is applied now - the choices per category stay as they are': {
        'en': 'Change these three of the profile that is applied now - the choices per category stay as they are',
        'de': 'Diese drei Angaben des angewendeten Profils jetzt ändern - die Auswahl je Kategorie bleibt, wie sie ist'},
    'Take the profile off': {
        'en': 'Take the profile off',
        'de': 'Profil entfernen'},
    'Remove the profile from the run; your own choices stay': {
        'en': 'Remove the profile from the run; your own choices stay',
        'de': 'Das Profil vom Lauf entfernen; Ihre eigenen Entscheidungen bleiben'},
    'The profile of the run': {
        'en': 'The profile of the run',
        'de': 'Das Profil des Laufs'},
    'What applying it changes': {
        'en': 'What applying it changes',
        'de': 'Was das Anwenden ändert'},
    "Keep what the run holds now - its profile's scope, rate and window and each choice per category - as a profile of your own, for every project": {
        'en': "Keep what the run holds now - its profile's scope, rate and window and each choice per category - as a profile of your own, for every project",
        'de': 'Behalten, was der Lauf jetzt hält - Geltungsbereich, Rate und Zeitfenster seines Profils und jede Auswahl je Kategorie - als eigenes Profil, für jedes Projekt'},
    'Write the chosen profile to a JSON file': {
        'en': 'Write the chosen profile to a JSON file',
        'de': 'Das gewählte Profil in eine JSON-Datei schreiben'},
    'Read a profile from a JSON file; it is checked strictly and never executed': {
        'en': 'Read a profile from a JSON file; it is checked strictly and never executed',
        'de': 'Ein Profil aus einer JSON-Datei lesen; es wird streng geprüft und nie ausgeführt'},
    'Delete the chosen profile of your own (the built-in ones are read-only)': {
        'en': 'Delete the chosen profile of your own (the built-in ones are read-only)',
        'de': 'Das gewählte eigene Profil löschen (die eingebauten sind schreibgeschützt)'},
    'Decisions per host': {
        'en': 'Decisions per host',
        'de': 'Entscheidungen je Host'},
    'No decision for one host: the choices hold for the whole run.': {
        'en': 'No decision for one host: the choices hold for the whole run.',
        'de': 'Keine Entscheidung für einen einzelnen Host: die Auswahl gilt für den ganzen Lauf.'},
    'Take the decision back': {
        'en': 'Take the decision back',
        'de': 'Entscheidung zurücknehmen'},
    "Remove your own decision for this host and kind (a profile's choice is changed with the profile)": {
        'en': "Remove your own decision for this host and kind (a profile's choice is changed with the profile)",
        'de': 'Ihre eigene Entscheidung für diesen Host und diese Art entfernen (die Auswahl eines Profils ändern Sie mit dem Profil)'},
    'The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the host (Hosts › Update sandbox-ai). {error}': {
        'en': 'The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the host (Hosts › Update sandbox-ai). {error}',
        'de': 'Das sandbox-ai auf {host} kann keine Pentest-Profile auflisten (es braucht 0.2.77 oder neuer): den Host aktualisieren (Hosts › sandbox-ai aktualisieren). {error}'},
    'Looking at what it changes…': {
        'en': 'Looking at what it changes…',
        'de': 'Es wird geprüft, was es ändert…'},
    'Done: the running sandbox uses it now.': {
        'en': 'Done: the running sandbox uses it now.',
        'de': 'Fertig: die laufende Sandbox verwendet es jetzt.'},
    'Done: the profile is off; your own choices stay.': {
        'en': 'Done: the profile is off; your own choices stay.',
        'de': 'Fertig: das Profil ist entfernt; Ihre eigenen Entscheidungen bleiben.'},
    'Name of the new profile (letters, digits, spaces and . _ : ( ) + -; up to 60). It keeps what this run holds now.': {
        'en': 'Name of the new profile (letters, digits, spaces and . _ : ( ) + -; up to 60). It keeps what this run holds now.',
        'de': 'Name des neuen Profils (Buchstaben, Ziffern, Leerzeichen und . _ : ( ) + -; bis 60). Es behält, was dieser Lauf jetzt hält.'},
    'A pentest profile is a named set of choices for the test actions, with the hosts it applies to, a rate limit per target host and a time window. Outside its hosts the strict defaults stay; outside the window its allowances are off. Your own choices for a kind or a host win over it.': {
        'en': 'A pentest profile is a named set of choices for the test actions, with the hosts it applies to, a rate limit per target host and a time window. Outside its hosts the strict defaults stay; outside the window its allowances are off. Your own choices for a kind or a host win over it.',
        'de': 'Ein Pentest-Profil ist ein benannter Satz von Auswahlen für die Testaktionen, mit den Hosts, für die es gilt, einer Ratenbegrenzung je Zielhost und einem Zeitfenster. Außerhalb dieser Hosts bleiben die strengen Standardwerte; außerhalb des Zeitfensters sind seine Freigaben aus. Ihre eigenen Entscheidungen für eine Art oder einen Host gehen vor.'},
    'Set by': {
        'en': 'Set by',
        'de': 'Festgelegt von'},
    'No profile is applied to this run.': {
        'en': 'No profile is applied to this run.',
        'de': 'Auf diesen Lauf ist kein Profil angewendet.'},
    'Applied: {name} - scope: {scope}; {rate}; window: {window} ({state}).': {
        'en': 'Applied: {name} - scope: {scope}; {rate}; window: {window} ({state}).',
        'de': 'Angewendet: {name} - Geltungsbereich: {scope}; {rate}; Zeitfenster: {window} ({state}).'},
    'Not possible: {error}': {
        'en': 'Not possible: {error}',
        'de': 'Nicht möglich: {error}'},
    'Choose a profile.': {
        'en': 'Choose a profile.',
        'de': 'Wählen Sie ein Profil.'},
    'The built-in profiles are read-only.': {
        'en': 'The built-in profiles are read-only.',
        'de': 'Die eingebauten Profile sind schreibgeschützt.'},
    "Held back by the administrator's policy: {kinds}.": {
        'en': "Held back by the administrator's policy: {kinds}.",
        'de': 'Von der Richtlinie des Administrators zurückgehalten: {kinds}.'},
    'Written: {file}': {
        'en': 'Written: {file}',
        'de': 'Geschrieben: {file}'},
    'Delete the profile {name}? Starts that name it will not find it.': {
        'en': 'Delete the profile {name}? Starts that name it will not find it.',
        'de': 'Das Profil {name} löschen? Starts, die es nennen, finden es nicht mehr.'},
    "{kind}: held back - the administrator's policy approves at most once, so nothing is loosened for the run.": {
        'en': "{kind}: held back - the administrator's policy approves at most once, so nothing is loosened for the run.",
        'de': '{kind}: zurückgehalten - die Richtlinie des Administrators erlaubt höchstens einmal, deshalb wird für den Lauf nichts gelockert.'},
    "{kind}: held back - the administrator's policy forbids loosening {held} (forbid_decide): only the administrator can change that.": {
        'en': "{kind}: held back - the administrator's policy forbids loosening {held} (forbid_decide): only the administrator can change that.",
        'de': '{kind}: zurückgehalten - die Richtlinie des Administrators verbietet, {held} zu lockern (forbid_decide): das kann nur der Administrator ändern.'},
    'Cannot read the profiles: {error}': {
        'en': 'Cannot read the profiles: {error}',
        'de': 'Die Profile lassen sich nicht lesen: {error}'},
    'Cannot read what it changes: {error}': {
        'en': 'Cannot read what it changes: {error}',
        'de': 'Was es ändert, lässt sich nicht lesen: {error}'},
    'No profile is applied to this run: apply one first.': {
        'en': 'No profile is applied to this run: apply one first.',
        'de': 'Auf diesen Lauf ist kein Profil angewendet: wenden Sie zuerst eines an.'},
    'Select a decision of your own first.': {
        'en': 'Select a decision of your own first.',
        'de': 'Wählen Sie zuerst eine eigene Entscheidung.'},
    "A profile's choice is changed with the profile, not here.": {
        'en': "A profile's choice is changed with the profile, not here.",
        'de': 'Die Auswahl eines Profils ändern Sie im Profil, nicht hier.'},
    'larger than {size} KiB: no profile': {
        'en': 'larger than {size} KiB: no profile',
        'de': 'größer als {size} KiB: kein Profil'},
    'A profile of that name is kept already. Replace it?': {
        'en': 'A profile of that name is kept already. Replace it?',
        'de': 'Ein Profil dieses Namens ist schon gespeichert. Ersetzen?'},
    'Imported: {what}': {
        'en': 'Imported: {what}',
        'de': 'Importiert: {what}'},
    'Applying it would change:': {
        'en': 'Applying it would change:',
        'de': 'Das Anwenden würde ändern:'},
    'Kept as a profile of your own: {name}.': {
        'en': 'Kept as a profile of your own: {name}.',
        'de': 'Als eigenes Profil gespeichert: {name}.'},
    'Deleted: {name}.': {
        'en': 'Deleted: {name}.',
        'de': 'Gelöscht: {name}.'},
    'Done: the running sandbox decides it as before.': {
        'en': 'Done: the running sandbox decides it as before.',
        'de': 'Fertig: die laufende Sandbox entscheidet es wieder wie zuvor.'},
    '(yours)': {
        'en': '(yours)',
        'de': '(eigenes)'},
    'every host': {
        'en': 'every host',
        'de': 'jeder Host'},
    'Your decision': {
        'en': 'Your decision',
        'de': 'Ihre Entscheidung'},
    'Profile {name}': {
        'en': 'Profile {name}',
        'de': 'Profil {name}'},
    'Test actions': {
        'en': 'Test actions',
        'de': 'Testaktionen'},
    'profile': {
        'en': 'profile',
        'de': 'Profil'},
    'Cut ({size} bytes in all).': {
        'en': 'Cut ({size} bytes in all).',
        'de': 'Abgeschnitten (insgesamt {size} Bytes).'},
    'Decoded from {encoding}; {size} bytes came over the wire.': {
        'en': 'Decoded from {encoding}; {size} bytes came over the wire.',
        'de': 'Aus {encoding} dekodiert; über die Leitung kamen {size} Bytes.'},
    '{encoding}: not decoded here, shown as received.': {
        'en': '{encoding}: not decoded here, shown as received.',
        'de': '{encoding}: hier nicht dekodiert, wie empfangen angezeigt.'},
    'Text with a few bytes that are no UTF-8.': {
        'en': 'Text with a few bytes that are no UTF-8.',
        'de': 'Text mit einigen Bytes, die kein UTF-8 sind.'},
    'The same body as connection {connection}, logged once in this part of the log.': {
        'en': 'The same body as connection {connection}, logged once in this part of the log.',
        'de': 'Derselbe Inhalt wie bei Verbindung {connection}, in diesem Teil des Protokolls nur einmal aufgezeichnet.'},
    'No body.': {
        'en': 'No body.',
        'de': 'Kein Inhalt.'},
    '{kind} ({type}), {size} bytes.\nSHA-256: {sha}\nNot stored: images, video and audio are kept in the connection log only with Settings > Privacy: Store images, video and audio.': {
        'en': '{kind} ({type}), {size} bytes.\nSHA-256: {sha}\nNot stored: images, video and audio are kept in the connection log only with Settings > Privacy: Store images, video and audio.',
        'de': '{kind} ({type}), {size} Bytes.\nSHA-256: {sha}\nNicht gespeichert: Bilder, Videos und Audio kommen nur mit Einstellungen > Datenschutz: Bilder, Videos und Audio speichern ins Verbindungsprotokoll.'},
    'Binary, {size} bytes; the log kept only the SHA-256 of what it held ({sha}) and its first bytes (connection_bodies is text).': {
        'en': 'Binary, {size} bytes; the log kept only the SHA-256 of what it held ({sha}) and its first bytes (connection_bodies is text).',
        'de': 'Binär, {size} Bytes; das Protokoll hat nur die SHA-256 dessen, was es hielt ({sha}), und die ersten Bytes behalten (connection_bodies ist text).'},
    "The body is the same as an earlier record's, logged once; it is not in what was read.": {
        'en': "The body is the same as an earlier record's, logged once; it is not in what was read.",
        'de': 'Der Inhalt ist derselbe wie bei einem früheren Eintrag und nur einmal aufgezeichnet; er ist nicht in dem, was gelesen wurde.'},
    'the proxy (sandbox-ai)': {
        'en': 'the proxy (sandbox-ai)',
        'de': 'der Proxy (sandbox-ai)'},
    'the server': {
        'en': 'the server',
        'de': 'der Server'},
    'Answered by: {who}': {
        'en': 'Answered by: {who}',
        'de': 'Beantwortet von: {who}'},
    'Cut: the proxy held too many answers at once ({size} bytes in all).': {
        'en': 'Cut: the proxy held too many answers at once ({size} bytes in all).',
        'de': 'Abgeschnitten: Der Proxy hielt zu viele Antworten gleichzeitig (insgesamt {size} Bytes).'},
    "Cut at {limit} KiB of {size} bytes (Settings > Privacy: the size of an answer's body).": {
        'en': "Cut at {limit} KiB of {size} bytes (Settings > Privacy: the size of an answer's body).",
        'de': 'Bei {limit} KiB von {size} Bytes abgeschnitten (Einstellungen > Datenschutz: Größe des Antwortinhalts).'},
    'Response': {
        'en': 'Response',
        'de': 'Antwort'},
    'Response headers': {
        'en': 'Response headers',
        'de': 'Antwort-Header'},
    'Headers': {
        'en': 'Headers',
        'de': 'Header'},
    'search in the body': {
        'en': 'search in the body',
        'de': 'im Inhalt suchen'},
    'Search in the body': {
        'en': 'Search in the body',
        'de': 'Im Inhalt suchen'},
    'Copy the body as it is shown': {
        'en': 'Copy the body as it is shown',
        'de': 'Den Inhalt so kopieren, wie er angezeigt wird'},
    'Save body as…': {
        'en': 'Save body as…',
        'de': 'Inhalt speichern unter…'},
    'Response body': {
        'en': 'Response body',
        'de': 'Antwortinhalt'},
    'Body': {
        'en': 'Body',
        'de': 'Inhalt'},
    "The proxy's own answer to the agent (status {status}):": {
        'en': "The proxy's own answer to the agent (status {status}):",
        'de': 'Die eigene Antwort des Proxys an den Agenten (Status {status}):'},
    'TLS to the server': {
        'en': 'TLS to the server',
        'de': 'TLS zum Server'},
    'name (SNI): {sni}': {
        'en': 'name (SNI): {sni}',
        'de': 'Name (SNI): {sni}'},
    'version: {version}, cipher {cipher} ({bits} bits)': {
        'en': 'version: {version}, cipher {cipher} ({bits} bits)',
        'de': 'Version: {version}, Cipher {cipher} ({bits} Bit)'},
    'protocol (ALPN): {alpn}, session resumed: {resumed}': {
        'en': 'protocol (ALPN): {alpn}, session resumed: {resumed}',
        'de': 'Protokoll (ALPN): {alpn}, Sitzung wieder aufgenommen: {resumed}'},
    'verification: {result}': {
        'en': 'verification: {result}',
        'de': 'Prüfung: {result}'},
    "TLS to the agent (the session CA's certificate)": {
        'en': "TLS to the agent (the session CA's certificate)",
        'de': 'TLS zum Agenten (Zertifikat der Sitzungs-CA)'},
    'version: {version}, cipher {cipher}': {
        'en': 'version: {version}, cipher {cipher}',
        'de': 'Version: {version}, Cipher {cipher}'},
    'What the proxy decided': {
        'en': 'What the proxy decided',
        'de': 'Was der Proxy entschieden hat'},
    'What the proxy changed in the request': {
        'en': 'What the proxy changed in the request',
        'de': 'Was der Proxy an der Anfrage geändert hat'},
    'connect': {
        'en': 'connect',
        'de': 'Verbindungsaufbau'},
    'TLS handshake': {
        'en': 'TLS handshake',
        'de': 'TLS-Handshake'},
    'first byte': {
        'en': 'first byte',
        'de': 'erstes Byte'},
    'in all': {
        'en': 'in all',
        'de': 'insgesamt'},
    'Timings (milliseconds)': {
        'en': 'Timings (milliseconds)',
        'de': 'Zeiten (Millisekunden)'},
    'TLS proxy': {
        'en': 'TLS proxy',
        'de': 'TLS-Proxy'},
    'Copy the debug record as it is shown': {
        'en': 'Copy the debug record as it is shown',
        'de': 'Den Debug-Eintrag so kopieren, wie er angezeigt wird'},
    'TLS proxy debug record': {
        'en': 'TLS proxy debug record',
        'de': 'Debug-Eintrag des TLS-Proxys'},
    "Choose a request to see the server's answer.": {
        'en': "Choose a request to see the server's answer.",
        'de': 'Wählen Sie eine Anfrage, um die Antwort des Servers zu sehen.'},
    'No answer: the proxy refused this request, or the connection did not get one.': {
        'en': 'No answer: the proxy refused this request, or the connection did not get one.',
        'de': 'Keine Antwort: Der Proxy hat diese Anfrage abgelehnt, oder die Verbindung bekam keine.'},
    'Status {status}': {
        'en': 'Status {status}',
        'de': 'Status {status}'},
    'Nothing of the body is stored in the log (an image, video or audio answer without the default response_media, or a download kept by its digest only).': {
        'en': 'Nothing of the body is stored in the log (an image, video or audio answer without the default response_media, or a download kept by its digest only).',
        'de': 'Vom Inhalt ist nichts im Protokoll gespeichert (eine Bild-, Video- oder Audio-Antwort ohne den Standard response_media, oder ein Download, der nur über seine Prüfsumme aufbewahrt wird).'},
    'certificate {number}: {subject}': {
        'en': 'certificate {number}: {subject}',
        'de': 'Zertifikat {number}: {subject}'},
    'issued by {issuer}': {
        'en': 'issued by {issuer}',
        'de': 'ausgestellt von {issuer}'},
    'valid {first} to {last}': {
        'en': 'valid {first} to {last}',
        'de': 'gültig {first} bis {last}'},
    'SHA-256 {sha}': {
        'en': 'SHA-256 {sha}',
        'de': 'SHA-256 {sha}'},
    'Choose a request to see what the TLS proxy did.': {
        'en': 'Choose a request to see what the TLS proxy did.',
        'de': 'Wählen Sie eine Anfrage, um zu sehen, was der TLS-Proxy getan hat.'},
    'This record has no debug record: the default tls_debug (Settings > Privacy) was off when it was logged, or it is not a request the proxy answered.': {
        'en': 'This record has no debug record: the default tls_debug (Settings > Privacy) was off when it was logged, or it is not a request the proxy answered.',
        'de': 'Dieser Eintrag hat keinen Debug-Eintrag: Der Standard tls_debug (Einstellungen > Datenschutz) war beim Aufzeichnen aus, oder es ist keine Anfrage, die der Proxy beantwortet hat.'},
    '{count} found': {
        'en': '{count} found',
        'de': '{count} gefunden'},
    'none found': {
        'en': 'none found',
        'de': 'nichts gefunden'},
    "not measured here (the sandbox's resolver answers before the proxy)": {
        'en': "not measured here (the sandbox's resolver answers before the proxy)",
        'de': 'hier nicht gemessen (der Resolver der Sandbox antwortet vor dem Proxy)'},
    "Size of an answer's body in the log": {
        'en': "Size of an answer's body in the log",
        'de': 'Größe des Antwortinhalts im Protokoll'},
    'Store images, video and audio': {
        'en': 'Store images, video and audio',
        'de': 'Bilder, Videos und Audio speichern'},
    'Debug the TLS proxy': {
        'en': 'Debug the TLS proxy',
        'de': 'Den TLS-Proxy debuggen'},
    "How much of the server's answer to each request the connection log keeps (Connections: Response). Up to 512 KiB by default; a longer body is cut and says so, its size kept. Applies from the next start (response_body_limit in {path}).": {
        'en': "How much of the server's answer to each request the connection log keeps (Connections: Response). Up to 512 KiB by default; a longer body is cut and says so, its size kept. Applies from the next start (response_body_limit in {path}).",
        'de': 'Wie viel von der Antwort des Servers auf jede Anfrage das Verbindungsprotokoll behält (Verbindungen: Antwort). Standardmäßig bis zu 512 KiB; ein längerer Inhalt wird abgeschnitten und sagt das, seine Größe bleibt. Gilt ab dem nächsten Start (response_body_limit in {path}).'},
    'Off (the default): an answer that is an image, a video or audio is not stored, only its type, size and SHA-256 (and why). Other binary bodies are stored up to the size above, as text is. Applies from the next start (response_media in {path}).': {
        'en': 'Off (the default): an answer that is an image, a video or audio is not stored, only its type, size and SHA-256 (and why). Other binary bodies are stored up to the size above, as text is. Applies from the next start (response_media in {path}).',
        'de': 'Aus (Standard): Eine Antwort, die ein Bild, ein Video oder Audio ist, wird nicht gespeichert, nur ihr Typ, ihre Größe und SHA-256 (und warum). Andere binäre Inhalte werden bis zur Größe oben gespeichert, wie Text. Gilt ab dem nächsten Start (response_media in {path}).'},
    "Show the server's answer to the chosen request beside it: status, headers, body": {
        'en': "Show the server's answer to the chosen request beside it: status, headers, body",
        'de': 'Die Antwort des Servers auf die gewählte Anfrage daneben zeigen: Status, Header, Inhalt'},
    'Show what the TLS proxy did for the chosen request: its TLS connections, its decisions, what it changed, the timings, its own answers (debugging)': {
        'en': 'Show what the TLS proxy did for the chosen request: its TLS connections, its decisions, what it changed, the timings, its own answers (debugging)',
        'de': 'Zeigen, was der TLS-Proxy für die gewählte Anfrage getan hat: seine TLS-Verbindungen, Entscheidungen, Änderungen, Zeiten und eigenen Antworten (Fehlersuche)'},
    'Off (the default): records keep exactly what the agent sent and received, logins too - the logs then hold credentials in clear text, in files no sandbox can reach. On: tokens and login headers become [redacted]. Applies from the next start (redact_activity in {path}).': {
        'en': 'Off (the default): records keep exactly what the agent sent and received, logins too - the logs then hold credentials in clear text, in files no sandbox can reach. On: tokens and login headers become [redacted]. Applies from the next start (redact_activity in {path}).',
        'de': 'Aus (Standard): Einträge behalten genau, was der Agent gesendet und empfangen hat, auch Anmeldungen - die Logs enthalten dann Zugangsdaten im Klartext, in Dateien, die keine Sandbox erreicht. An: Token und Anmelde-Header werden zu [redacted]. Gilt ab dem nächsten Start (redact_activity in {path}).'},
    'Off (the default). On: the log keeps, per request, what the TLS proxy negotiated, decided and changed, the timings and its own answers; Connections then offers a TLS proxy pane. Applies from the next start (tls_debug in {path}).': {
        'en': 'Off (the default). On: the log keeps, per request, what the TLS proxy negotiated, decided and changed, the timings and its own answers; Connections then offers a TLS proxy pane. Applies from the next start (tls_debug in {path}).',
        'de': 'Aus (Standard). An: Das Log behält je Anfrage, was der TLS-Proxy ausgehandelt, entschieden und geändert hat, die Zeiten und seine eigenen Antworten; Verbindungen bietet dann ein TLS-Proxy-Fenster. Gilt ab dem nächsten Start (tls_debug in {path}).'},
    'Shown: the first {size} MiB of the body; Save body as… keeps all of it.': {
        'en': 'Shown: the first {size} MiB of the body; Save body as… keeps all of it.',
        'de': 'Gezeigt: die ersten {size} MiB des Inhalts; Inhalt speichern unter… behält alles.'},
    'Cannot read the pentest profiles on {host}: {error}': {
        'en': 'Cannot read the pentest profiles on {host}: {error}',
        'de': 'Die Pentest-Profile auf {host} lassen sich nicht lesen: {error}'},
    'shell': {
        'en': 'shell',
        'de': 'Shell'},
    'SFTP': {
        'en': 'SFTP',
        'de': 'SFTP'},
    'scp': {
        'en': 'scp',
        'de': 'scp'},
    'forward': {
        'en': 'forward',
        'de': 'Weiterleitung'},
    'live': {
        'en': 'live',
        'de': 'live'},
    'ended: {reason}': {
        'en': 'ended: {reason}',
        'de': 'beendet: {reason}'},
    '{word} {id} ({run})': {
        'en': '{word} {id} ({run})',
        'de': '{word} {id} ({run})'},
    'SSH sessions': {
        'en': 'SSH sessions',
        'de': 'SSH-Sitzungen'},
    'No SSH session of a running sandbox. A start with an SSH key of mode proxy records every ssh, scp, sftp and git session of the agent here.': {
        'en': 'No SSH session of a running sandbox. A start with an SSH key of mode proxy records every ssh, scp, sftp and git session of the agent here.',
        'de': 'Keine SSH-Sitzung einer laufenden Sandbox. Ein Start mit einem SSH-Schlüssel im Modus proxy zeichnet hier jede ssh-, scp-, sftp- und git-Sitzung des Agenten auf.'},
    'What the SSH sessions do now': {
        'en': 'What the SSH sessions do now',
        'de': 'Was die SSH-Sitzungen gerade tun'},
    'Replay a recording': {
        'en': 'Replay a recording',
        'de': 'Aufzeichnung abspielen'},
    'asciicast (*.cast);;All files (*)': {
        'en': 'asciicast (*.cast);;All files (*)',
        'de': 'asciicast (*.cast);;Alle Dateien (*)'},
    'SSH replay {file}': {
        'en': 'SSH replay {file}',
        'de': 'SSH-Wiedergabe {file}'},
    'Type into the session': {
        'en': 'Type into the session',
        'de': 'In die Sitzung tippen'},
    'A line for {id} of {run}; Enter is added. It is marked as yours in the recording.': {
        'en': 'A line for {id} of {run}; Enter is added. It is marked as yours in the recording.',
        'de': 'Eine Zeile für {id} von {run}; Enter wird angehängt. In der Aufzeichnung ist sie als Ihre markiert.'},
    'In': {
        'en': 'In',
        'de': 'Ein'},
    'Out': {
        'en': 'Out',
        'de': 'Aus'},
    'Watch': {
        'en': 'Watch',
        'de': 'Zusehen'},
    'The selected session in a terminal tab: what it shows from its start, then live (sandbox-ai ssh-keys watch)': {
        'en': 'The selected session in a terminal tab: what it shows from its start, then live (sandbox-ai ssh-keys watch)',
        'de': 'Die gewählte Sitzung in einem Terminal-Tab: was sie zeigt, von Anfang an, dann live (sandbox-ai ssh-keys watch)'},
    'Watch and type': {
        'en': 'Watch and type',
        'de': 'Zusehen und tippen'},
    'The same, and what you type goes into the session, marked as yours in the recording (Ctrl-] leaves)': {
        'en': 'The same, and what you type goes into the session, marked as yours in the recording (Ctrl-] leaves)',
        'de': 'Dasselbe, und was Sie tippen, geht in die Sitzung, in der Aufzeichnung als Ihres markiert (Strg-] verlässt es)'},
    'Type…': {
        'en': 'Type…',
        'de': 'Tippen…'},
    'One line into the selected live session (sandbox-ai ssh-keys inject), marked as yours in the recording': {
        'en': 'One line into the selected live session (sandbox-ai ssh-keys inject), marked as yours in the recording',
        'de': 'Eine Zeile in die gewählte laufende Sitzung (sandbox-ai ssh-keys inject), in der Aufzeichnung als Ihre markiert'},
    'End session…': {
        'en': 'End session…',
        'de': 'Sitzung beenden…'},
    "End the selected live session at once: the agent's ssh connection closes (sandbox-ai ssh-keys kill)": {
        'en': "End the selected live session at once: the agent's ssh connection closes (sandbox-ai ssh-keys kill)",
        'de': 'Die gewählte laufende Sitzung sofort beenden: die ssh-Verbindung des Agenten wird geschlossen (sandbox-ai ssh-keys kill)'},
    'Replay': {
        'en': 'Replay',
        'de': 'Abspielen'},
    'The recording of the selected shell or command in a terminal tab (sandbox-ai ssh-keys replay)': {
        'en': 'The recording of the selected shell or command in a terminal tab (sandbox-ai ssh-keys replay)',
        'de': 'Die Aufzeichnung der gewählten Shell oder des gewählten Befehls in einem Terminal-Tab (sandbox-ai ssh-keys replay)'},
    'Replay a recording…': {
        'en': 'Replay a recording…',
        'de': 'Aufzeichnung abspielen…'},
    'Play a .cast file (asciicast v2) of an SSH session, also of an ended run': {
        'en': 'Play a .cast file (asciicast v2) of an SSH session, also of an ended run',
        'de': 'Eine .cast-Datei (asciicast v2) einer SSH-Sitzung abspielen, auch eines beendeten Laufs'},
    'The SSH sessions could not be read: {error}': {
        'en': 'The SSH sessions could not be read: {error}',
        'de': 'Die SSH-Sitzungen lassen sich nicht lesen: {error}'},
    'Only a live shell or command takes typing.': {
        'en': 'Only a live shell or command takes typing.',
        'de': 'Nur eine laufende Shell oder ein laufender Befehl nimmt Eingaben an.'},
    'Only a live session is ended.': {
        'en': 'Only a live session is ended.',
        'de': 'Nur eine laufende Sitzung wird beendet.'},
    'Only a shell or a command is recorded as text; SFTP, scp and forwards are listed.': {
        'en': 'Only a shell or a command is recorded as text; SFTP, scp and forwards are listed.',
        'de': 'Nur eine Shell oder ein Befehl wird als Text aufgezeichnet; SFTP, scp und Weiterleitungen werden aufgelistet.'},
    'SSH watch': {
        'en': 'SSH watch',
        'de': 'SSH-Zusehen'},
    'SSH replay': {
        'en': 'SSH replay',
        'de': 'SSH-Wiedergabe'},
    "A recording of an SSH session is a .cast file (sNNNN.cast in the folder ssh-TIME-RUN of the run's log directory).": {
        'en': "A recording of an SSH session is a .cast file (sNNNN.cast in the folder ssh-TIME-RUN of the run's log directory).",
        'de': 'Die Aufzeichnung einer SSH-Sitzung ist eine .cast-Datei (sNNNN.cast im Ordner ssh-ZEIT-LAUF des Log-Verzeichnisses des Laufs).'},
    'End session': {
        'en': 'End session',
        'de': 'Sitzung beenden'},
    "End the SSH session {id} of {run} ({what})? The agent's ssh connection closes at once.": {
        'en': "End the SSH session {id} of {run} ({what})? The agent's ssh connection closes at once.",
        'de': 'Die SSH-Sitzung {id} von {run} ({what}) beenden? Die ssh-Verbindung des Agenten wird sofort geschlossen.'},
    "{host} keeps none of these secrets that the start uses, and this machine does:\n\n{list}\n\nCopy them from this machine to {host}? Each value goes over SSH into {host}'s secret store and stays there: whoever controls {host} can use it. A value is never shown or logged.": {
        'en': "{host} keeps none of these secrets that the start uses, and this machine does:\n\n{list}\n\nCopy them from this machine to {host}? Each value goes over SSH into {host}'s secret store and stays there: whoever controls {host} can use it. A value is never shown or logged.",
        'de': '{host} hat keines dieser Geheimnisse, die der Start verwendet, dieser Rechner aber schon:\n\n{list}\n\nSie von diesem Rechner nach {host} kopieren? Jeder Wert geht über SSH in den Geheimnisspeicher von {host} und bleibt dort: Wer {host} kontrolliert, kann ihn benutzen. Ein Wert wird nie angezeigt oder protokolliert.'},
    'This machine keeps none of these secrets that the start uses:\n\n{list}': {
        'en': 'This machine keeps none of these secrets that the start uses:\n\n{list}',
        'de': 'Dieser Rechner hat keines dieser Geheimnisse, die der Start verwendet:\n\n{list}'},
    '{host} keeps none of these secrets that the start uses, and this machine keeps none either:\n\n{list}': {
        'en': '{host} keeps none of these secrets that the start uses, and this machine keeps none either:\n\n{list}',
        'de': '{host} hat keines dieser Geheimnisse, die der Start verwendet, und dieser Rechner auch nicht:\n\n{list}'},
    '{name}: kept on {hosts}. There, run: sandbox-ai secrets send {name} {target} (when that host knows {target}), or keep it on this machine first (the Credentials page).': {
        'en': '{name}: kept on {hosts}. There, run: sandbox-ai secrets send {name} {target} (when that host knows {target}), or keep it on this machine first (the Credentials page).',
        'de': '{name}: liegt auf {hosts}. Dort ausführen: sandbox-ai secrets send {name} {target} (wenn dieser Host {target} kennt), oder es zuerst auf diesem Rechner ablegen (Seite Zugangsdaten).'},
    '{name}: kept on no host this machine knows. Keep it on the Credentials page of {target}.': {
        'en': '{name}: kept on no host this machine knows. Keep it on the Credentials page of {target}.',
        'de': '{name}: liegt auf keinem Host, den dieser Rechner kennt. Auf der Seite Zugangsdaten von {target} ablegen.'},
    '{name}: kept on {hosts}. Send it here from there: sandbox-ai secrets send {name} THIS_MACHINE (this machine as that host names it), or keep it on the Credentials page.': {
        'en': '{name}: kept on {hosts}. Send it here from there: sandbox-ai secrets send {name} THIS_MACHINE (this machine as that host names it), or keep it on the Credentials page.',
        'de': '{name}: liegt auf {hosts}. Von dort hierher schicken: sandbox-ai secrets send {name} THIS_MACHINE (dieser Rechner, wie dieser Host ihn nennt), oder auf der Seite Zugangsdaten ablegen.'},
    '{name}: kept on no host this machine knows. Keep it on the Credentials page.': {
        'en': '{name}: kept on no host this machine knows. Keep it on the Credentials page.',
        'de': '{name}: liegt auf keinem Host, den dieser Rechner kennt. Auf der Seite Zugangsdaten ablegen.'},
    'Copy these keys to {host}?': {
        'en': 'Copy these keys to {host}?',
        'de': 'Diese Schlüssel auf {host} kopieren?'},
    'Secrets missing on {host}': {
        'en': 'Secrets missing on {host}',
        'de': 'Geheimnisse fehlen auf {host}'},
    'These keys were not copied to {host}:\n\n{list}\n\nStart anyway? The start then says what is missing.': {
        'en': 'These keys were not copied to {host}:\n\n{list}\n\nStart anyway? The start then says what is missing.',
        'de': 'Diese Schlüssel wurden nicht auf {host} kopiert:\n\n{list}\n\nTrotzdem starten? Der Start sagt dann, was fehlt.'},
    'Not copied': {
        'en': 'Not copied',
        'de': 'Nicht kopiert'},
    'Certificates and TLS…': {
        'en': 'Certificates and TLS…',
        'de': 'Zertifikate und TLS…'},
    "A server whose certificate the system does not trust, for this run now: allow or deny it per host, trust a CA file for a host, pass a host's TLS unopened": {
        'en': "A server whose certificate the system does not trust, for this run now: allow or deny it per host, trust a CA file for a host, pass a host's TLS unopened",
        'de': 'Ein Server, dessen Zertifikat das System nicht vertraut, für diesen Lauf jetzt: pro Host erlauben oder ablehnen, eine CA-Datei für einen Host vertrauen, das TLS eines Hosts ungeöffnet durchreichen'},
    "The server's certificate is not trusted ({why}), and this host is always checked (the model provider, an --llm server, a host the proxy holds a key for): give its CA with --upstream-ca HOST=FILE.": {
        'en': "The server's certificate is not trusted ({why}), and this host is always checked (the model provider, an --llm server, a host the proxy holds a key for): give its CA with --upstream-ca HOST=FILE.",
        'de': 'Das Zertifikat des Servers wird nicht vertraut ({why}), und dieser Host wird immer geprüft (der Modell-Provider, ein --llm-Server, ein Host, für den der Proxy einen Schlüssel hält): geben Sie seine CA mit --upstream-ca HOST=DATEI.'},
    'Untrusted certificates': {
        'en': 'Untrusted certificates',
        'de': 'Nicht vertrauenswürdige Zertifikate'},
    "The server's certificate is not trusted ({why}). The program was shown a certificate nothing trusts, so it fails as it would on the server itself (curl -k goes on, inspected). It is yours to lift, no restart: Allow this… (a certificate of the session CA, no -k needed), Trust a CA… (verified for real) or Pass unopened…": {
        'en': "The server's certificate is not trusted ({why}). The program was shown a certificate nothing trusts, so it fails as it would on the server itself (curl -k goes on, inspected). It is yours to lift, no restart: Allow this… (a certificate of the session CA, no -k needed), Trust a CA… (verified for real) or Pass unopened…",
        'de': 'Das Zertifikat des Servers wird nicht vertraut ({why}). Das Programm sah ein Zertifikat, dem nichts vertraut, und scheitert wie am Server selbst (curl -k geht weiter, geprüft). Sie heben es auf, ohne Neustart: Das erlauben… (ein Zertifikat der Sitzungs-CA, kein -k nötig), CA vertrauen… (wirklich geprüft) oder Ungeöffnet durchreichen…'},
    'Trust a CA…': {
        'en': 'Trust a CA…',
        'de': 'CA vertrauen…'},
    'An untrusted certificate: give the CA file that signed it, so that the host is verified for real (net allow --upstream-ca HOST=FILE; no restart)': {
        'en': 'An untrusted certificate: give the CA file that signed it, so that the host is verified for real (net allow --upstream-ca HOST=FILE; no restart)',
        'de': 'Ein nicht vertrauenswürdiges Zertifikat: Geben Sie die CA-Datei, die es signiert hat, damit der Host wirklich geprüft wird (net allow --upstream-ca HOST=DATEI; kein Neustart)'},
    'Pass unopened…': {
        'en': 'Pass unopened…',
        'de': 'Ungeöffnet durchreichen…'},
    "An untrusted certificate: pass the host's TLS through the proxy unopened (net allow --no-inspect HOST; no restart; nothing the proxy checks sees it)": {
        'en': "An untrusted certificate: pass the host's TLS through the proxy unopened (net allow --no-inspect HOST; no restart; nothing the proxy checks sees it)",
        'de': 'Ein nicht vertrauenswürdiges Zertifikat: das TLS des Hosts ungeöffnet durch den Proxy reichen (net allow --no-inspect HOST; kein Neustart; nichts, was der Proxy prüft, sieht es)'},
    'An untrusted certificate': {
        'en': 'An untrusted certificate',
        'de': 'Ein nicht vertrauenswürdiges Zertifikat'},
    "--upstream-ca needs the connection proxy (it verifies the server's certificate).": {
        'en': "--upstream-ca needs the connection proxy (it verifies the server's certificate).",
        'de': '--upstream-ca braucht den Verbindungs-Proxy (er prüft das Zertifikat des Servers).'},
    '{host}: its certificate is checked against a CA of yours': {
        'en': '{host}: its certificate is checked against a CA of yours',
        'de': '{host}: sein Zertifikat wird gegen eine CA von Ihnen geprüft'},
    "A CA for a host is 'HOST=FILE', e.g. 'grid.example.org=/home/me/ca.pem': {value}": {
        'en': "A CA for a host is 'HOST=FILE', e.g. 'grid.example.org=/home/me/ca.pem': {value}",
        'de': "Eine CA für einen Host ist 'HOST=DATEI', z. B. 'grid.example.org=/home/me/ca.pem': {value}"},
    'A server whose certificate the system does not trust (self-signed, expired, a private CA) is not reset. Deny: a program that checks fails as on the server itself, curl -k works. Allow: it is shown a certificate of the session CA and works without -k. Not for the model provider or an --llm server.': {
        'en': 'A server whose certificate the system does not trust (self-signed, expired, a private CA) is not reset. Deny: a program that checks fails as on the server itself, curl -k works. Allow: it is shown a certificate of the session CA and works without -k. Not for the model provider or an --llm server.',
        'de': 'Ein Server, dessen Zertifikat das System nicht vertraut (selbstsigniert, abgelaufen, private CA), wird nicht zurückgesetzt. Ablehnen: Ein Programm, das prüft, scheitert wie am Server selbst, curl -k geht. Erlauben: Es sieht ein Zertifikat der Sitzungs-CA und läuft ohne -k. Nicht für den Modell-Provider oder einen --llm-Server.'},
    "Give the CA file (PEM) that signed the server's certificate: the proxy checks the host against it as well as against the system's CAs, so the traffic is verified for real. The file is read on the computer of the sandbox, copied into the proxy's directory and never into the sandbox.": {
        'en': "Give the CA file (PEM) that signed the server's certificate: the proxy checks the host against it as well as against the system's CAs, so the traffic is verified for real. The file is read on the computer of the sandbox, copied into the proxy's directory and never into the sandbox.",
        'de': 'Geben Sie die CA-Datei (PEM), die das Zertifikat des Servers signiert hat: Der Proxy prüft den Host gegen sie und gegen die System-CAs, der Verkehr wird also wirklich geprüft. Die Datei wird auf dem Rechner der Sandbox gelesen, in das Verzeichnis des Proxys kopiert und nie in die Sandbox.'},
    "The host's TLS passes the proxy unopened from the next connection on, for programs that do not accept the session CA: only its name is logged - no rule, no URL guard, no secret guard, no push check sees what goes there.": {
        'en': "The host's TLS passes the proxy unopened from the next connection on, for programs that do not accept the session CA: only its name is logged - no rule, no URL guard, no secret guard, no push check sees what goes there.",
        'de': 'Das TLS des Hosts geht ab der nächsten Verbindung ungeöffnet durch den Proxy, für Programme, die die Sitzungs-CA nicht annehmen: nur sein Name wird protokolliert - keine Regel, kein URL-Wächter, kein Geheimnis-Wächter, keine Push-Prüfung sieht, was dorthin geht.'},
    'Deny (mirror the failure)': {
        'en': 'Deny (mirror the failure)',
        'de': 'Ablehnen (den Fehler spiegeln)'},
    'Trust a CA': {
        'en': 'Trust a CA',
        'de': 'CA vertrauen'},
    'Pass unopened': {
        'en': 'Pass unopened',
        'de': 'Ungeöffnet durchreichen'},
    'Result': {
        'en': 'Result',
        'de': 'Ergebnis'},
    'Untrusted certificates by host': {
        'en': 'Untrusted certificates by host',
        'de': 'Nicht vertrauenswürdige Zertifikate je Host'},
    'Host, such as lab.example.test (empty: every host of this run)': {
        'en': 'Host, such as lab.example.test (empty: every host of this run)',
        'de': 'Host, z. B. lab.example.test (leer: jeder Host dieses Laufs)'},
    'What the proxy does': {
        'en': 'What the proxy does',
        'de': 'Was der Proxy tut'},
    'Also write it into the project file (--decide untrusted-certs@HOST=VALUE): every later start of this project decides it without asking': {
        'en': 'Also write it into the project file (--decide untrusted-certs@HOST=VALUE): every later start of this project decides it without asking',
        'de': 'Auch in die Projektdatei schreiben (--decide untrusted-certs@HOST=WERT): Jeder spätere Start dieses Projekts entscheidet es ohne Frage'},
    'Back to the default': {
        'en': 'Back to the default',
        'de': 'Zurück zum Standard'},
    'Take the selected setting away: Deny (the failure is mirrored)': {
        'en': 'Take the selected setting away: Deny (the failure is mirrored)',
        'de': 'Die gewählte Einstellung wegnehmen: Ablehnen (der Fehler wird gespiegelt)'},
    'Revocation': {
        'en': 'Revocation',
        'de': 'Sperrprüfung'},
    'Soft (unknown passes, recorded)': {
        'en': 'Soft (unknown passes, recorded)',
        'de': 'Weich (unbekannt geht durch, wird vermerkt)'},
    'Hard (unknown fails)': {
        'en': 'Hard (unknown fails)',
        'de': 'Hart (unbekannt scheitert)'},
    'Off (the CA is not asked)': {
        'en': 'Off (the CA is not asked)',
        'de': 'Aus (die CA wird nicht gefragt)'},
    'A trusted certificate can still be revoked by its CA, and most programs never check. The proxy asks the CA (OCSP, else the CRL) and shows a revoked one like an untrusted one. Soft: where nobody can say, the connection passes and the log says so. Hard: that fails too. Off: no question.': {
        'en': 'A trusted certificate can still be revoked by its CA, and most programs never check. The proxy asks the CA (OCSP, else the CRL) and shows a revoked one like an untrusted one. Soft: where nobody can say, the connection passes and the log says so. Hard: that fails too. Off: no question.',
        'de': 'Ein vertrauenswürdiges Zertifikat kann von seiner CA gesperrt sein, und die meisten Programme prüfen das nie. Der Proxy fragt die CA (OCSP, sonst CRL) und zeigt ein gesperrtes wie ein nicht vertrauenswürdiges. Weich: Wo niemand es sagen kann, geht die Verbindung durch, das Protokoll vermerkt es. Hart: Dann scheitert sie auch. Aus: Keine Frage an die CA.'},
    'Revocation checks by host': {
        'en': 'Revocation checks by host',
        'de': 'Sperrprüfungen je Host'},
    'Also write it into the project file (--decide revocation@HOST=VALUE)': {
        'en': 'Also write it into the project file (--decide revocation@HOST=VALUE)',
        'de': 'Auch in die Projektdatei schreiben (--decide revocation@HOST=WERT)'},
    'Take the selected setting away: Soft (an unknown status passes, recorded)': {
        'en': 'Take the selected setting away: Soft (an unknown status passes, recorded)',
        'de': 'Die gewählte Einstellung wegnehmen: Weich (ein unbekannter Status geht durch, wird vermerkt)'},
    'Done: the default holds again (an unknown status passes, recorded).': {
        'en': 'Done: the default holds again (an unknown status passes, recorded).',
        'de': 'Fertig: Der Standard gilt wieder (ein unbekannter Status geht durch, wird vermerkt).'},
    'signature: {signature}, key: {keyinfo}': {
        'en': 'signature: {signature}, key: {keyinfo}',
        'de': 'Signatur: {signature}, Schlüssel: {keyinfo}'},
    'weak: {weak} (the proxy hides this from the program)': {
        'en': 'weak: {weak} (the proxy hides this from the program)',
        'de': 'schwach: {weak} (der Proxy verbirgt das vor dem Programm)'},
    'revocation: {status}': {
        'en': 'revocation: {status}',
        'de': 'Sperrprüfung: {status}'},
    'Hosts with a CA of yours': {
        'en': 'Hosts with a CA of yours',
        'de': 'Hosts mit einer CA von Ihnen'},
    'Host or *.domain': {
        'en': 'Host or *.domain',
        'de': 'Host oder *.Domain'},
    "The CA's PEM file": {
        'en': "The CA's PEM file",
        'de': 'Die PEM-Datei der CA'},
    'CA file': {
        'en': 'CA file',
        'de': 'CA-Datei'},
    'Browse…': {
        'en': 'Browse…',
        'de': 'Durchsuchen…'},
    'Also write it into the project file (--upstream-ca HOST=FILE)': {
        'en': 'Also write it into the project file (--upstream-ca HOST=FILE)',
        'de': 'Auch in die Projektdatei schreiben (--upstream-ca HOST=DATEI)'},
    'Trust it now': {
        'en': 'Trust it now',
        'de': 'Jetzt vertrauen'},
    'Take back': {
        'en': 'Take back',
        'de': 'Zurücknehmen'},
    'Hosts passed unopened': {
        'en': 'Hosts passed unopened',
        'de': 'Ungeöffnet durchgereichte Hosts'},
    'Also write it into the project file (--no-inspect HOST)': {
        'en': 'Also write it into the project file (--no-inspect HOST)',
        'de': 'Auch in die Projektdatei schreiben (--no-inspect HOST)'},
    'Pass it unopened': {
        'en': 'Pass it unopened',
        'de': 'Ungeöffnet durchreichen'},
    'Open it again': {
        'en': 'Open it again',
        'de': 'Wieder öffnen'},
    'Certificates (*.pem *.crt *.cer);;All files (*)': {
        'en': 'Certificates (*.pem *.crt *.cer);;All files (*)',
        'de': 'Zertifikate (*.pem *.crt *.cer);;Alle Dateien (*)'},
    'Done: {host} is checked against that CA from the next connection on.': {
        'en': 'Done: {host} is checked against that CA from the next connection on.',
        'de': 'Fertig: {host} wird ab der nächsten Verbindung gegen diese CA geprüft.'},
    'Done: the TLS of {host} passes unopened from the next connection on.': {
        'en': 'Done: the TLS of {host} passes unopened from the next connection on.',
        'de': 'Fertig: Das TLS von {host} geht ab der nächsten Verbindung ungeöffnet durch.'},
    'Certificates and TLS of {run}': {
        'en': 'Certificates and TLS of {run}',
        'de': 'Zertifikate und TLS von {run}'},
    'Done: the default holds again (the failure is mirrored).': {
        'en': 'Done: the default holds again (the failure is mirrored).',
        'de': 'Fertig: Der Standard gilt wieder (der Fehler wird gespiegelt).'},
    'Done: taken back from the next connection on.': {
        'en': 'Done: taken back from the next connection on.',
        'de': 'Fertig: ab der nächsten Verbindung zurückgenommen.'},
    'every host of this run': {
        'en': 'every host of this run',
        'de': 'jeder Host dieses Laufs'},
    "A server whose certificate the system does not trust, for the selected running sandbox, now and without a restart: allow it for a host (a certificate of the session CA: no -k needed) or deny it (the failure is mirrored), trust a CA file of yours for a host, pass a host's TLS unopened (sandbox-ai approvals kinds, net allow --upstream-ca, net allow --no-inspect)": {
        'en': "A server whose certificate the system does not trust, for the selected running sandbox, now and without a restart: allow it for a host (a certificate of the session CA: no -k needed) or deny it (the failure is mirrored), trust a CA file of yours for a host, pass a host's TLS unopened (sandbox-ai approvals kinds, net allow --upstream-ca, net allow --no-inspect)",
        'de': 'Ein Server, dessen Zertifikat das System nicht vertraut, für die gewählte laufende Sandbox, jetzt und ohne Neustart: für einen Host erlauben (ein Zertifikat der Sitzungs-CA: kein -k nötig) oder ablehnen (der Fehler wird gespiegelt), eine CA-Datei von Ihnen für einen Host vertrauen, das TLS eines Hosts ungeöffnet durchreichen (sandbox-ai approvals kinds, net allow --upstream-ca, net allow --no-inspect)'},
    'The run this log belongs to is not known here.': {
        'en': 'The run this log belongs to is not known here.',
        'de': 'Der Lauf, zu dem dieses Log gehört, ist hier nicht bekannt.'},
    'Allow untrusted certificate for {host} (this run)': {
        'en': 'Allow untrusted certificate for {host} (this run)',
        'de': 'Nicht vertrauenswürdiges Zertifikat für {host} erlauben (dieser Lauf)'},
    'Allow untrusted certificate for {host} (this run and keep)': {
        'en': 'Allow untrusted certificate for {host} (this run and keep)',
        'de': 'Nicht vertrauenswürdiges Zertifikat für {host} erlauben (dieser Lauf, und behalten)'},
    'Trust a CA for {host}…': {
        'en': 'Trust a CA for {host}…',
        'de': 'CA für {host} vertrauen…'},
    'Pass {host} unopened…': {
        'en': 'Pass {host} unopened…',
        'de': '{host} ungeöffnet durchreichen…'},
    'Untrusted certificates allowed for': {
        'en': 'Untrusted certificates allowed for',
        'de': 'Nicht vertrauenswürdige Zertifikate erlaubt für'},
    'Hosts whose certificate the system does not trust (self-signed, expired, a private CA), one per line: their programs get a certificate of the session CA and work without -k (--decide untrusted-certs@HOST=allow). Otherwise a program that checks fails as on the server itself, curl -k works.': {
        'en': 'Hosts whose certificate the system does not trust (self-signed, expired, a private CA), one per line: their programs get a certificate of the session CA and work without -k (--decide untrusted-certs@HOST=allow). Otherwise a program that checks fails as on the server itself, curl -k works.',
        'de': 'Hosts, deren Zertifikat das System nicht vertraut (selbstsigniert, abgelaufen, private CA), einer je Zeile: Ihre Programme sehen ein Zertifikat der Sitzungs-CA und funktionieren ohne -k (--decide untrusted-certs@HOST=allow). Sonst scheitert ein Programm, das prüft, wie am Server selbst, curl -k geht.'},
    'Not a host name (a DNS name in lower case, no scheme, port or wildcard): {hosts}': {
        'en': 'Not a host name (a DNS name in lower case, no scheme, port or wildcard): {hosts}',
        'de': 'Kein Hostname (ein DNS-Name in Kleinbuchstaben, ohne Schema, Port oder Wildcard): {hosts}'},
    'CA file of a host (HOST=FILE)': {
        'en': 'CA file of a host (HOST=FILE)',
        'de': 'CA-Datei eines Hosts (HOST=DATEI)'},
    "A server whose certificate the system does not trust: its programs fail as on the server, curl -k works. First box, one host per line: its programs get a certificate of the session CA and work without -k (saved in {path}). Second box: a host's CA file (PEM). A running sandbox: Certificates and TLS….": {
        'en': "A server whose certificate the system does not trust: its programs fail as on the server, curl -k works. First box, one host per line: its programs get a certificate of the session CA and work without -k (saved in {path}). Second box: a host's CA file (PEM). A running sandbox: Certificates and TLS….",
        'de': 'Ein Server, dessen Zertifikat das System nicht vertraut: Seine Programme scheitern wie am Server selbst, curl -k geht. Erstes Feld, ein Host je Zeile: Seine Programme sehen ein Zertifikat der Sitzungs-CA und laufen ohne -k (gespeichert in {path}). Zweites Feld: die CA-Datei (PEM) eines Hosts. Laufende Sandbox: Zertifikate und TLS….'},
    'Edit project file (.sandbox-ai.json)…': {
        'en': 'Edit project file (.sandbox-ai.json)…',
        'de': 'Projektdatei bearbeiten (.sandbox-ai.json)…'},
    'Choose one folder or one {name}.': {
        'en': 'Choose one folder or one {name}.',
        'de': 'Wählen Sie einen Ordner oder eine {name}.'},
    'Choose a folder or a {name}.': {
        'en': 'Choose a folder or a {name}.',
        'de': 'Wählen Sie einen Ordner oder eine {name}.'},
    'The .sandbox-ai.json of this folder in an editor that shows errors as you type and suggests options (Ctrl+Space); one is made where there is none': {
        'en': 'The .sandbox-ai.json of this folder in an editor that shows errors as you type and suggests options (Ctrl+Space); one is made where there is none',
        'de': 'Die .sandbox-ai.json dieses Ordners in einem Editor, der Fehler beim Tippen zeigt und Optionen vorschlägt (Strg+Leertaste); wo keine ist, wird eine angelegt'},
    'It ended: its project folder is in the file manager.': {
        'en': 'It ended: its project folder is in the file manager.',
        'de': 'Sie ist beendet: ihr Projektordner ist im Dateimanager.'},
    'This start names no project folder.': {
        'en': 'This start names no project folder.',
        'de': 'Dieser Start nennt keinen Projektordner.'},
    'Text of the project file': {
        'en': 'Text of the project file',
        'de': 'Text der Projektdatei'},
    'Help for the option under the cursor': {
        'en': 'Help for the option under the cursor',
        'de': 'Hilfe zur Option unter dem Cursor'},
    'Put the cursor on an option or a key for its help. Ctrl+Space suggests what fits the text typed so far.': {
        'en': 'Put the cursor on an option or a key for its help. Ctrl+Space suggests what fits the text typed so far.',
        'de': 'Setzen Sie den Cursor auf eine Option oder einen Schlüssel für die Hilfe. Strg+Leertaste schlägt vor, was zum bisher Getippten passt.'},
    'Problems': {
        'en': 'Problems',
        'de': 'Probleme'},
    'Suggest…': {
        'en': 'Suggest…',
        'de': 'Vorschlagen…'},
    'List the options or keys that fit what is typed at the cursor, with help and an example (Ctrl+Space)': {
        'en': 'List the options or keys that fit what is typed at the cursor, with help and an example (Ctrl+Space)',
        'de': 'Die Optionen oder Schlüssel auflisten, die zum Getippten am Cursor passen, mit Hilfe und einem Beispiel (Strg+Leertaste)'},
    'Next problem': {
        'en': 'Next problem',
        'de': 'Nächstes Problem'},
    'Go to the next problem of the text (F8; Shift+F8: the one before)': {
        'en': 'Go to the next problem of the text (F8; Shift+F8: the one before)',
        'de': 'Zum nächsten Problem des Textes (F8; Umschalt+F8: zum vorigen)'},
    'Write the file (asks first if it changed on disk meanwhile)': {
        'en': 'Write the file (asks first if it changed on disk meanwhile)',
        'de': 'Die Datei schreiben (fragt zuerst, wenn sie sich inzwischen auf der Platte geändert hat)'},
    'Close without saving (asks first about changes not saved)': {
        'en': 'Close without saving (asks first about changes not saved)',
        'de': 'Ohne Speichern schließen (fragt zuerst nach nicht gespeicherten Änderungen)'},
    'Show what the launcher would trust and ask first: a start refuses a file that is not trusted': {
        'en': 'Show what the launcher would trust and ask first: a start refuses a file that is not trusted',
        'de': 'Zeigen, was der Launcher vertrauen würde, und zuerst fragen: Ein Start lehnt eine Datei ab, der nicht vertraut ist'},
    'Reload the rules': {
        'en': 'Reload the rules',
        'de': 'Regeln neu laden'},
    'The running session reads its HTTP rules anew, as this file and yours hold them now': {
        'en': 'The running session reads its HTTP rules anew, as this file and yours hold them now',
        'de': 'Die laufende Sitzung liest ihre HTTP-Regeln neu, so wie diese Datei und Ihre sie jetzt enthalten'},
    'Restart now with this file': {
        'en': 'Restart now with this file',
        'de': 'Jetzt mit dieser Datei neu starten'},
    'Not now': {
        'en': 'Not now',
        'de': 'Jetzt nicht'},
    'Close this bar': {
        'en': 'Close this bar',
        'de': 'Diese Leiste schließen'},
    'Its connection proxy holds the rules as this file has them now.': {
        'en': 'Its connection proxy holds the rules as this file has them now.',
        'de': 'Ihr Verbindungs-Proxy hält die Regeln jetzt so, wie diese Datei sie hat.'},
    'Project file: {name}': {
        'en': 'Project file: {name}',
        'de': 'Projektdatei: {name}'},
    'Example:': {
        'en': 'Example:',
        'de': 'Beispiel:'},
    'Edit project file': {
        'en': 'Edit project file',
        'de': 'Projektdatei bearbeiten'},
    'The file would be longer than {size}.': {
        'en': 'The file would be longer than {size}.',
        'de': 'Die Datei wäre länger als {size}.'},
    'Not a host of sandbox-ai: nothing to trust here.': {
        'en': 'Not a host of sandbox-ai: nothing to trust here.',
        'de': 'Kein Host von sandbox-ai: hier gibt es nichts zu vertrauen.'},
    'The file is trusted now.': {
        'en': 'The file is trusted now.',
        'de': 'Der Datei wird jetzt vertraut.'},
    'The saved file is trusted as it was before.': {
        'en': 'The saved file is trusted as it was before.',
        'de': 'Der gespeicherten Datei wird vertraut wie vorher.'},
    'It could not be trusted: {error}': {
        'en': 'It could not be trusted: {error}',
        'de': 'Der Datei konnte nicht vertraut werden: {error}'},
    'The running session reads it at its next start.': {
        'en': 'The running session reads it at its next start.',
        'de': 'Die laufende Sitzung liest sie bei ihrem nächsten Start.'},
    'There is no {name} here yet: this is a new one (nothing is written until you Save).': {
        'en': 'There is no {name} here yet: this is a new one (nothing is written until you Save).',
        'de': 'Hier gibt es noch keine {name}: Dies ist eine neue (es wird nichts geschrieben, bis Sie speichern).'},
    'No problems': {
        'en': 'No problems',
        'de': 'Keine Probleme'},
    '{errors} errors, {warnings} warnings': {
        'en': '{errors} errors, {warnings} warnings',
        'de': '{errors} Fehler, {warnings} Warnungen'},
    'One of: {choices}': {
        'en': 'One of: {choices}',
        'de': 'Eines von: {choices}'},
    'Also written: {names}': {
        'en': 'Also written: {names}',
        'de': 'Auch geschrieben: {names}'},
    'It may be given more than once.': {
        'en': 'It may be given more than once.',
        'de': 'Sie darf mehrfach angegeben werden.'},
    'Group: {group}': {
        'en': 'Group: {group}',
        'de': 'Gruppe: {group}'},
    'This sandbox-ai is too old to suggest options: update it (sandbox-ai update).': {
        'en': 'This sandbox-ai is too old to suggest options: update it (sandbox-ai update).',
        'de': 'Dieses sandbox-ai ist zu alt, um Optionen vorzuschlagen: Aktualisieren Sie es (sandbox-ai update).'},
    'Nothing to suggest here.': {
        'en': 'Nothing to suggest here.',
        'de': 'Hier gibt es nichts vorzuschlagen.'},
    'Not saved: {why} (line {line}, column {column}).': {
        'en': 'Not saved: {why} (line {line}, column {column}).',
        'de': 'Nicht gespeichert: {why} (Zeile {line}, Spalte {column}).'},
    'Saved with {count} problem(s) the launcher would refuse; the first: {why} (line {line}).': {
        'en': 'Saved with {count} problem(s) the launcher would refuse; the first: {why} (line {line}).',
        'de': 'Gespeichert mit {count} Problem(en), die der Launcher ablehnen würde; das erste: {why} (Zeile {line}).'},
    '{name} is no longer there: it was removed or moved since it was opened. Write it anew here?': {
        'en': '{name} is no longer there: it was removed or moved since it was opened. Write it anew here?',
        'de': '{name} ist nicht mehr da: Sie wurde seit dem Öffnen entfernt oder verschoben. Hier neu schreiben?'},
    'Write anew': {
        'en': 'Write anew',
        'de': 'Neu schreiben'},
    '{name} changed on disk since it was opened - the agent writes this file too. Replace it with your text?': {
        'en': '{name} changed on disk since it was opened - the agent writes this file too. Replace it with your text?',
        'de': '{name} hat sich seit dem Öffnen auf der Platte geändert - der Agent schreibt diese Datei auch. Mit Ihrem Text ersetzen?'},
    '{name} cannot be replaced through a temporary file here: {why} Write it in place (not atomic)?': {
        'en': '{name} cannot be replaced through a temporary file here: {why} Write it in place (not atomic)?',
        'de': '{name} kann hier nicht über eine temporäre Datei ersetzt werden: {why} An Ort und Stelle schreiben (nicht atomar)?'},
    '{name} is being saved right now. Close the window anyway?': {
        'en': '{name} is being saved right now. Close the window anyway?',
        'de': '{name} wird gerade gespeichert. Das Fenster trotzdem schließen?'},
    'This file is longer than {size}: it is not edited here.': {
        'en': 'This file is longer than {size}: it is not edited here.',
        'de': 'Diese Datei ist länger als {size}: Sie wird hier nicht bearbeitet.'},
    "This file is not text (UTF-8): open it in the file manager's hex editor.": {
        'en': "This file is not text (UTF-8): open it in the file manager's hex editor.",
        'de': 'Diese Datei ist kein Text (UTF-8): Öffnen Sie sie im Hex-Editor des Dateimanagers.'},
    'It is not trusted: a start refuses it until you review it.': {
        'en': 'It is not trusted: a start refuses it until you review it.',
        'de': 'Der Datei wird nicht vertraut: Ein Start lehnt sie ab, bis Sie sie prüfen.'},
    'Start the session again: its sandbox is set up anew and the agent continues its conversation (asked first)': {
        'en': 'Start the session again: its sandbox is set up anew and the agent continues its conversation (asked first)',
        'de': 'Die Sitzung neu starten: Ihre Sandbox wird neu aufgebaut, und der Agent setzt sein Gespräch fort (es wird vorher gefragt)'},
    'Review and trust the file first.': {
        'en': 'Review and trust the file first.',
        'de': 'Prüfen Sie die Datei zuerst und vertrauen Sie ihr.'},
    'The session is stopped: it reads the file when it starts again.': {
        'en': 'The session is stopped: it reads the file when it starts again.',
        'de': 'Die Sitzung ist gestoppt: Sie liest die Datei, wenn sie wieder startet.'},
    'This file is not trusted (it changed since you trusted it, or was never trusted): a start refuses it until you review it. Saving writes it and leaves it untrusted.': {
        'en': 'This file is not trusted (it changed since you trusted it, or was never trusted): a start refuses it until you review it. Saving writes it and leaves it untrusted.',
        'de': 'Dieser Datei wird nicht vertraut (sie hat sich geändert, seit Sie ihr vertraut haben, oder ihr wurde nie vertraut): Ein Start lehnt sie ab, bis Sie sie prüfen. Speichern schreibt sie und lässt sie unvertraut.'},
    '{name} has changes that are not saved. Read the file again and discard them?': {
        'en': '{name} has changes that are not saved. Read the file again and discard them?',
        'de': '{name} hat nicht gespeicherte Änderungen. Die Datei neu lesen und sie verwerfen?'},
    'Resume the session with this file': {
        'en': 'Resume the session with this file',
        'de': 'Die Sitzung mit dieser Datei fortsetzen'},
    'This run keeps the file it started with; a new start reads this one.': {
        'en': 'This run keeps the file it started with; a new start reads this one.',
        'de': 'Dieser Lauf behält die Datei, mit der er gestartet ist; ein neuer Start liest diese.'},
    'A new start in this folder reads it.': {
        'en': 'A new start in this folder reads it.',
        'de': 'Ein neuer Start in diesem Ordner liest sie.'},
    'The project file of this start in an editor that shows errors as you type and suggests options (Ctrl+Space); after a save: restart the session with it': {
        'en': 'The project file of this start in an editor that shows errors as you type and suggests options (Ctrl+Space); after a save: restart the session with it',
        'de': 'Die Projektdatei dieses Starts in einem Editor, der Fehler beim Tippen zeigt und Optionen vorschlägt (Strg+Leertaste); nach dem Speichern: die Sitzung damit neu starten'},
    # what you kept 'always' that a start does not read (2026-12-12)
    'Take in what you kept always?': {
        'en': 'Take in what you kept always?',
        'de': 'Übernehmen, was Sie auf „immer“ gestellt haben?'},
    "These {count} allowances you chose 'always' for are not part of this start ({why}): take them in now?": {
        'en': "These {count} allowances you chose 'always' for are not part of this start ({why}): take them in now?",
        'de': 'Diese {count} Freigaben, die Sie auf „immer“ gestellt haben, gehören nicht zu diesem Start ({why}): jetzt übernehmen?'},
    "This allowance you chose 'always' for is not part of this start ({why}): take it in now?": {
        'en': "This allowance you chose 'always' for is not part of this start ({why}): take it in now?",
        'de': 'Diese Freigabe, die Sie auf „immer“ gestellt haben, gehört nicht zu diesem Start ({why}): jetzt übernehmen?'},
    'it does not read the project file': {
        'en': 'it does not read the project file',
        'de': 'er liest die Projektdatei nicht'},
    'Taken in, they hold for this start only; the project file is not changed. sandbox-ai net show lists what was kept.': {
        'en': 'Taken in, they hold for this start only; the project file is not changed. sandbox-ai net show lists what was kept.',
        'de': 'Übernommen gelten sie nur für diesen Start; die Projektdatei wird nicht geändert. sandbox-ai net show listet auf, was behalten wurde.'},
    'Take them in': {
        'en': 'Take them in',
        'de': 'Übernehmen'},
    'Start without': {
        'en': 'Start without',
        'de': 'Ohne starten'},
    'This start does not have them; the next start asks again': {
        'en': 'This start does not have them; the next start asks again',
        'de': 'Dieser Start hat sie nicht; der nächste Start fragt wieder'},
    'Domain': {
        'en': 'Domain',
        'de': 'Domain'},
    'Host port': {
        'en': 'Host port',
        'de': 'Host-Port'},
    'TLS exception': {
        'en': 'TLS exception',
        'de': 'TLS-Ausnahme'},
    'Security test setting': {
        'en': 'Security test setting',
        'de': 'Einstellung der Sicherheitstests'},
    'in the project file': {
        'en': 'in the project file',
        'de': 'in der Projektdatei'},
    'Kept always for this project: {count}': {
        'en': 'Kept always for this project: {count}',
        'de': 'Für dieses Projekt immer behalten: {count}'},
    '{count} not in this run: {what}': {
        'en': '{count} not in this run: {what}',
        'de': '{count} nicht in diesem Lauf: {what}'},
    'Keep the project file trusted?': {
        'en': 'Keep the project file trusted?',
        'de': 'Projektdatei vertrauenswürdig lassen?'},
    'Your edit is trusted for the next start of this project.': {
        'en': 'Your edit is trusted for the next start of this project.',
        'de': 'Ihre Änderung gilt beim nächsten Start dieses Projekts als vertrauenswürdig.'},
    'Trust a CA for this host?': {
        'en': 'Trust a CA for this host?',
        'de': 'Einer CA für diesen Host vertrauen?'},
    "The proxy accepts {host}'s certificate when this CA signed it.": {
        'en': "The proxy accepts {host}'s certificate when this CA signed it.",
        'de': 'Der Proxy akzeptiert das Zertifikat von {host}, wenn diese CA es signiert hat.'},
    'Pass this host unopened?': {
        'en': 'Pass this host unopened?',
        'de': 'Diesen Host ungeöffnet durchlassen?'},
    'The proxy no longer sees inside the TLS of {host}: no rules, no secret guard, no pentest rules for it.': {
        'en': 'The proxy no longer sees inside the TLS of {host}: no rules, no secret guard, no pentest rules for it.',
        'de': 'Der Proxy sieht nicht mehr in das TLS von {host}: keine Regeln, kein Secret-Guard, keine Pentest-Regeln dafür.'},
    'Instructions': {
        'en': 'Instructions',
        'de': 'Anweisungen'},
    'First prompt': {
        'en': 'First prompt',
        'de': 'Erster Prompt'},
    'a task of your library, or your own text': {
        'en': 'a task of your library, or your own text',
        'de': 'eine Aufgabe Ihrer Bibliothek oder Ihr eigener Text'},
    'Replaces the built-in prompt': {
        'en': 'Replaces the built-in prompt',
        'de': 'Ersetzt den eingebauten Prompt'},
    'The text: what the agent is told (fixed text, no variables)': {
        'en': 'The text: what the agent is told (fixed text, no variables)',
        'de': 'Der Text: was dem Agenten gesagt wird (fester Text, keine Variablen)'},
    'Preview for': {
        'en': 'Preview for',
        'de': 'Vorschau für'},
    'Name of the copy (letters, digits, spaces and . _ : ( ) + -; up to 60). It is one of your own, which you can edit.': {
        'en': 'Name of the copy (letters, digits, spaces and . _ : ( ) + -; up to 60). It is one of your own, which you can edit.',
        'de': 'Name der Kopie (Buchstaben, Ziffern, Leerzeichen und . _ : ( ) + -; bis zu 60). Sie ist eine Ihrer eigenen und lässt sich bearbeiten.'},
    'Saved prompts for your agents. Instructions are told to the agent every turn, appended to its built-in prompt or replacing it where it can; a task is its first prompt. Templates are read-only: duplicate one to adapt it. Start with --instructions NAME and --prompt NAME, or choose them on the Board.': {
        'en': 'Saved prompts for your agents. Instructions are told to the agent every turn, appended to its built-in prompt or replacing it where it can; a task is its first prompt. Templates are read-only: duplicate one to adapt it. Start with --instructions NAME and --prompt NAME, or choose them on the Board.',
        'de': 'Gespeicherte Prompts für Ihre Agenten. Anweisungen bekommt der Agent in jedem Zug, an seinen eingebauten Prompt angehängt oder ihn ersetzend, wo er es kann; eine Aufgabe ist sein erster Prompt. Vorlagen sind schreibgeschützt: Duplizieren Sie eine, um sie anzupassen. Starten Sie mit --instructions NAME und --prompt NAME oder wählen Sie sie auf dem Board.'},
    'Replaces': {
        'en': 'Replaces',
        'de': 'Ersetzt'},
    'New': {
        'en': 'New',
        'de': 'Neu'},
    "Instructions only. Where the agent can replace its built-in prompt (Claude Code, Codex, OpenCode, Qwen Code, Pi, oh-my-pi, Letta Code for a new agent, DeepSeek Harness its persona) these take its place; elsewhere they are appended, and the start says so. sandbox-ai's own note is always added.": {
        'en': "Instructions only. Where the agent can replace its built-in prompt (Claude Code, Codex, OpenCode, Qwen Code, Pi, oh-my-pi, Letta Code for a new agent, DeepSeek Harness its persona) these take its place; elsewhere they are appended, and the start says so. sandbox-ai's own note is always added.",
        'de': 'Nur für Anweisungen. Wo der Agent seinen eingebauten Prompt ersetzen lassen kann (Claude Code, Codex, OpenCode, Qwen Code, Pi, oh-my-pi, Letta Code bei einem neuen Agenten, DeepSeek Harness seine Persona), nehmen diese seinen Platz ein; wo er es nicht kann, werden sie angehängt, und der Start sagt es. Der eigene Hinweis von sandbox-ai kommt immer hinzu.'},
    "A prompt's text is at most {size} KiB.": {
        'en': "A prompt's text is at most {size} KiB.",
        'de': 'Der Text eines Prompts hat höchstens {size} KiB.'},
    'Delete the prompt {name}? A start that names it will not find it.': {
        'en': 'Delete the prompt {name}? A start that names it will not find it.',
        'de': 'Den Prompt {name} löschen? Ein Start, der ihn nennt, findet ihn nicht mehr.'},
    'The built-in templates are read-only: Duplicate… keeps a copy under your own name to adapt.': {
        'en': 'The built-in templates are read-only: Duplicate… keeps a copy under your own name to adapt.',
        'de': 'Die eingebauten Vorlagen sind schreibgeschützt: Duplizieren… legt eine Kopie unter Ihrem Namen zum Anpassen an.'},
    'Keep this prompt as one of your own (a file of your user in ~/.config/sandbox-ai/prompts)': {
        'en': 'Keep this prompt as one of your own (a file of your user in ~/.config/sandbox-ai/prompts)',
        'de': 'Diesen Prompt als einen Ihrer eigenen behalten (eine Datei Ihres Benutzers in ~/.config/sandbox-ai/prompts)'},
    'The built-in templates cannot be deleted.': {
        'en': 'The built-in templates cannot be deleted.',
        'de': 'Die eingebauten Vorlagen lassen sich nicht löschen.'},
    'Delete the prompt of your own': {
        'en': 'Delete the prompt of your own',
        'de': 'Den eigenen Prompt löschen'},
    'This sandbox-ai has no prompt library yet (sandbox-ai prompts): update it.': {
        'en': 'This sandbox-ai has no prompt library yet (sandbox-ai prompts): update it.',
        'de': 'Dieses sandbox-ai hat noch keine Prompt-Bibliothek (sandbox-ai prompts): aktualisieren Sie es.'},
    'larger than {size} KiB: no prompt': {
        'en': 'larger than {size} KiB: no prompt',
        'de': 'größer als {size} KiB: kein Prompt'},
    'A prompt of that name is kept already. Replace it?': {
        'en': 'A prompt of that name is kept already. Replace it?',
        'de': 'Ein Prompt dieses Namens ist schon gespeichert. Ersetzen?'},
    'Kept: {name}.': {
        'en': 'Kept: {name}.',
        'de': 'Gespeichert: {name}.'},
    'Kept as a prompt of your own: {name}.': {
        'en': 'Kept as a prompt of your own: {name}.',
        'de': 'Als eigener Prompt gespeichert: {name}.'},
    "What the agent is told for every turn: a prompt of your library (the Prompts page), appended to its built-in prompt beside sandbox-ai's own note - or replacing it, where the prompt says so and the agent has a way. --instructions": {
        'en': "What the agent is told for every turn: a prompt of your library (the Prompts page), appended to its built-in prompt beside sandbox-ai's own note - or replacing it, where the prompt says so and the agent has a way. --instructions",
        'de': 'Was der Agent in jedem Zug gesagt bekommt: ein Prompt Ihrer Bibliothek (die Seite Prompts), dem eingebauten Prompt neben dem eigenen Hinweis von sandbox-ai angehängt - oder ihn ersetzend, wo der Prompt es sagt und der Agent einen Weg hat. --instructions'},
    'This sandbox-ai has no prompt library yet: update it': {
        'en': 'This sandbox-ai has no prompt library yet: update it',
        'de': 'Dieses sandbox-ai hat noch keine Prompt-Bibliothek: aktualisieren Sie es'},
    "The first prompt of the start, in the agent's own form: a task of your library (the Prompts page), or any text you type. A resume of a stopped session does not give it again. --prompt": {
        'en': "The first prompt of the start, in the agent's own form: a task of your library (the Prompts page), or any text you type. A resume of a stopped session does not give it again. --prompt",
        'de': 'Der erste Prompt des Starts, in der Form des Agenten: eine Aufgabe Ihrer Bibliothek (die Seite Prompts) oder ein beliebiger Text. Eine Fortsetzung einer angehaltenen Sitzung gibt ihn nicht noch einmal. --prompt'},
    "Saved instructions and first prompts for your agents: templates and your own, appended to the agent's built-in prompt or replacing it.": {
        'en': "Saved instructions and first prompts for your agents: templates and your own, appended to the agent's built-in prompt or replacing it.",
        'de': 'Gespeicherte Anweisungen und erste Prompts für Ihre Agenten: Vorlagen und eigene, dem eingebauten Prompt des Agenten angehängt oder ihn ersetzend.'},
    'Duplicate a template, adapt it, and start an agent with --instructions NAME.': {
        'en': 'Duplicate a template, adapt it, and start an agent with --instructions NAME.',
        'de': 'Duplizieren Sie eine Vorlage, passen Sie sie an und starten Sie einen Agenten mit --instructions NAME.'},
    'One line of text - or the name of a prompt of your library (the Prompts page): its text is then the role': {
        'en': 'One line of text - or the name of a prompt of your library (the Prompts page): its text is then the role',
        'de': 'Eine Zeile Text - oder der Name eines Prompts Ihrer Bibliothek (die Seite Prompts): Sein Text ist dann die Rolle'},
    'Allow all once…': {
        'en': 'Allow all once…',
        'de': 'Alle einmal erlauben…'},
    'Allow all for this run…': {
        'en': 'Allow all for this run…',
        'de': 'Alle für diesen Lauf erlauben…'},
    'Allow all always…': {
        'en': 'Allow all always…',
        'de': 'Alle immer erlauben…'},
    'Deny all for this run': {
        'en': 'Deny all for this run',
        'de': 'Alle für diesen Lauf ablehnen'},
    'Deny all once': {
        'en': 'Deny all once',
        'de': 'Alle einmal ablehnen'},
    'Block all always': {
        'en': 'Block all always',
        'de': 'Alle immer sperren'},
    'Choose a host or a sandbox above first: these buttons act on the open questions of what is chosen.': {
        'en': 'Choose a host or a sandbox above first: these buttons act on the open questions of what is chosen.',
        'de': 'Wählen Sie oben zuerst einen Host oder eine Sandbox: Diese Schaltflächen wirken auf die offenen Rückfragen des Gewählten.'},
    'The answers are on their way.': {
        'en': 'The answers are on their way.',
        'de': 'Die Antworten sind unterwegs.'},
    "Nothing there can be allowed all at once: no question is open, or each is a canary's alarm, a page to open or a known malicious package, which are answered one by one.": {
        'en': "Nothing there can be allowed all at once: no question is open, or each is a canary's alarm, a page to open or a known malicious package, which are answered one by one.",
        'de': 'Dort lässt sich nichts auf einmal erlauben: Es ist keine Rückfrage offen, oder jede ist der Alarm eines Canary, eine zu öffnende Seite oder ein bekannt bösartiges Paket - diese werden einzeln beantwortet.'},
    'No question is open there.': {
        'en': 'No question is open there.',
        'de': 'Dort ist keine Rückfrage offen.'},
    'Sandbox:': {
        'en': 'Sandbox:',
        'de': 'Sandbox:'},
    "Whose questions are listed: every sandbox's of the host chosen, or one's. Those that run come first, then those that ended and left answers. The buttons below the answers act on the sandbox chosen": {
        'en': "Whose questions are listed: every sandbox's of the host chosen, or one's. Those that run come first, then those that ended and left answers. The buttons below the answers act on the sandbox chosen",
        'de': 'Wessen Rückfragen aufgelistet werden: die aller Sandboxen des gewählten Hosts oder die einer einzelnen. Zuerst die laufenden, dann die beendeten, die Antworten hinterlassen haben. Die Schaltflächen unter den Antworten wirken auf die gewählte Sandbox'},
    'All sandboxes': {
        'en': 'All sandboxes',
        'de': 'Alle Sandboxen'},
    'every sandbox on this machine': {
        'en': 'every sandbox on this machine',
        'de': 'jede Sandbox auf diesem Rechner'},
    'every sandbox on {host}': {
        'en': 'every sandbox on {host}',
        'de': 'jede Sandbox auf {host}'},
    'Allow all open questions…': {
        'en': 'Allow all open questions…',
        'de': 'Alle offenen Rückfragen erlauben…'},
    'Allow all open questions': {
        'en': 'Allow all open questions',
        'de': 'Alle offenen Rückfragen erlauben'},
    'Deny all open questions': {
        'en': 'Deny all open questions',
        'de': 'Alle offenen Rückfragen ablehnen'},
    'Block everything new': {
        'en': 'Block everything new',
        'de': 'Alles Neue sperren'},
    'Ask again about everything new': {
        'en': 'Ask again about everything new',
        'de': 'Zu allem Neuen wieder fragen'},
    'Each is allowed this one time only ({count} now): the next same request is asked again.': {
        'en': 'Each is allowed this one time only ({count} now): the next same request is asked again.',
        'de': 'Jede wird nur dieses eine Mal erlaubt ({count} jetzt): Die nächste gleiche Anfrage wird wieder gefragt.'},
    'Each is allowed until its sandbox stops ({count} now); a name stays pinned.': {
        'en': 'Each is allowed until its sandbox stops ({count} now); a name stays pinned.',
        'de': 'Jede wird erlaubt, bis ihre Sandbox stoppt ({count} jetzt); ein Name bleibt festgesetzt.'},
    "Each is allowed, and kept for the project where sandbox-ai can keep it (a connection's address, a name); a push, a request or a tool call at most for the run ({count} now).": {
        'en': "Each is allowed, and kept for the project where sandbox-ai can keep it (a connection's address, a name); a push, a request or a tool call at most for the run ({count} now).",
        'de': 'Jede wird erlaubt und, wo sandbox-ai es behalten kann (die Adresse einer Verbindung, ein Name), für das Projekt gemerkt; ein Push, eine Anfrage oder ein Tool-Aufruf höchstens für den Lauf ({count} jetzt).'},
    'Each is refused, and not asked again in this run ({count} now).': {
        'en': 'Each is refused, and not asked again in this run ({count} now).',
        'de': 'Jede wird abgelehnt und in diesem Lauf nicht noch einmal gefragt ({count} jetzt).'},
    'Each is refused this time only ({count} now): the sandbox may ask again.': {
        'en': 'Each is refused this time only ({count} now): the sandbox may ask again.',
        'de': 'Jede wird nur dieses Mal abgelehnt ({count} jetzt): Die Sandbox darf wieder fragen.'},
    'A name or an address is blocked for the project, at every later start; any other question is refused for this run ({count} now).': {
        'en': 'A name or an address is blocked for the project, at every later start; any other question is refused for this run ({count} now).',
        'de': 'Ein Name oder eine Adresse wird für das Projekt gesperrt, bei jedem späteren Start; jede andere Rückfrage wird für diesen Lauf abgelehnt ({count} jetzt).'},
    'A sandbox that ended has nothing to decide.': {
        'en': 'A sandbox that ended has nothing to decide.',
        'de': 'Eine beendete Sandbox hat nichts zu entscheiden.'},
    'No sandbox runs there.': {
        'en': 'No sandbox runs there.',
        'de': 'Dort läuft keine Sandbox.'},
    'Allow all open questions: {what}': {
        'en': 'Allow all open questions: {what}',
        'de': 'Alle offenen Rückfragen erlauben: {what}'},
    'Sending the answers…': {
        'en': 'Sending the answers…',
        'de': 'Die Antworten werden gesendet…'},
    "Allows every open question of {what} that can be allowed all at once ({count} now), each as its own Allow would, with the scope chosen: sandbox-ai approvals allow --all [--run RUN] --scope SCOPE. A canary's alarm, a page to open and a known malicious package stay open for you. Asked first.": {
        'en': "Allows every open question of {what} that can be allowed all at once ({count} now), each as its own Allow would, with the scope chosen: sandbox-ai approvals allow --all [--run RUN] --scope SCOPE. A canary's alarm, a page to open and a known malicious package stay open for you. Asked first.",
        'de': 'Erlaubt jede offene Rückfrage von {what}, die sich auf einmal erlauben lässt ({count} jetzt), jede so, wie ihr eigenes Erlauben sie beantworten würde, mit dem gewählten Umfang: sandbox-ai approvals allow --all [--run RUN] --scope SCOPE. Der Alarm eines Canary, eine zu öffnende Seite und ein bekannt bösartiges Paket bleiben für Sie offen. Vorher wird gefragt.'},
    'Refuses every open question of {what} ({count} now), with the scope chosen: sandbox-ai approvals deny --all [--run RUN] --scope SCOPE. At once, without a question: Undo takes it back for a few seconds.': {
        'en': 'Refuses every open question of {what} ({count} now), with the scope chosen: sandbox-ai approvals deny --all [--run RUN] --scope SCOPE. At once, without a question: Undo takes it back for a few seconds.',
        'de': 'Lehnt jede offene Rückfrage von {what} ab ({count} jetzt), mit dem gewählten Umfang: sandbox-ai approvals deny --all [--run RUN] --scope SCOPE. Sofort und ohne Rückfrage: Rückgängig nimmt es einige Sekunden lang zurück.'},
    'Refuses without a question, from now on, what a decision covers whole: young packages, brand-new packages and pushes with warnings (sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny). Connections and name lookups have no such decision and are still asked about one by one: Deny all open questions refuses what waits now, the kill switch (Sessions) stops the network at once.': {
        'en': 'Refuses without a question, from now on, what a decision covers whole: young packages, brand-new packages and pushes with warnings (sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny). Connections and name lookups have no such decision and are still asked about one by one: Deny all open questions refuses what waits now, the kill switch (Sessions) stops the network at once.',
        'de': 'Lehnt von jetzt an ohne Rückfrage ab, was sich als Ganzes entscheiden lässt: junge Pakete, ganz neue Pakete und Pushes mit Warnungen (sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny). Für Verbindungen und Namensauflösungen gibt es keine solche Entscheidung, sie werden weiter einzeln gefragt: Alle offenen Rückfragen ablehnen lehnt ab, was jetzt wartet, der Kill-Switch (Sitzungen) kappt das Netzwerk sofort.'},
    'Takes it back: young packages, brand-new packages and pushes with warnings are asked about again (sandbox-ai approvals kinds RUN young-packages=ask new-packages=ask pushes=ask).': {
        'en': 'Takes it back: young packages, brand-new packages and pushes with warnings are asked about again (sandbox-ai approvals kinds RUN young-packages=ask new-packages=ask pushes=ask).',
        'de': 'Nimmt es zurück: Zu jungen Paketen, ganz neuen Paketen und Pushes mit Warnungen wird wieder gefragt (sandbox-ai approvals kinds RUN young-packages=ask new-packages=ask pushes=ask).'},
    'sandbox-ai refused the answers.': {
        'en': 'sandbox-ai refused the answers.',
        'de': 'sandbox-ai hat die Antworten abgelehnt.'},
    "Left to you: {count} (a canary's alarm, a page to open or a known malicious package: answer each yourself).": {
        'en': "Left to you: {count} (a canary's alarm, a page to open or a known malicious package: answer each yourself).",
        'de': 'Ihnen überlassen: {count} (der Alarm eines Canary, eine zu öffnende Seite oder ein bekannt bösartiges Paket: Beantworten Sie jede selbst).'},
    'Not answered: {count} ({why}).': {
        'en': 'Not answered: {count} ({why}).',
        'de': 'Nicht beantwortet: {count} ({why}).'},
    'Not changed': {
        'en': 'Not changed',
        'de': 'Nicht geändert'},
    "More than the administrator's policy, the run's security mode or the kinds of these questions allow.": {
        'en': "More than the administrator's policy, the run's security mode or the kinds of these questions allow.",
        'de': 'Mehr, als die Richtlinie des Administrators, der Sicherheitsmodus des Laufs oder die Art dieser Rückfragen erlauben.'},
    'Allow all': {
        'en': 'Allow all',
        'de': 'Alle erlauben'},
    'Everything new is refused for {what}: young packages, brand-new packages and pushes with warnings are refused without a question; open questions of those kinds refused now: {count}.': {
        'en': 'Everything new is refused for {what}: young packages, brand-new packages and pushes with warnings are refused without a question; open questions of those kinds refused now: {count}.',
        'de': 'Alles Neue wird für {what} abgelehnt: Junge Pakete, ganz neue Pakete und Pushes mit Warnungen werden ohne Rückfrage abgelehnt; jetzt abgelehnte offene Rückfragen dieser Arten: {count}.'},
    'Asked again for {what}: young packages, brand-new packages and pushes with warnings wait for your answer again.': {
        'en': 'Asked again for {what}: young packages, brand-new packages and pushes with warnings wait for your answer again.',
        'de': 'Für {what} wird wieder gefragt: Junge Pakete, ganz neue Pakete und Pushes mit Warnungen warten wieder auf Ihre Antwort.'},
    'Open questions allowed {scope}: {count}, {what}.': {
        'en': 'Open questions allowed {scope}: {count}, {what}.',
        'de': 'Offene Rückfragen {scope} erlaubt: {count}, {what}.'},
    'Open questions refused {scope}: {count}, {what}.': {
        'en': 'Open questions refused {scope}: {count}, {what}.',
        'de': 'Offene Rückfragen {scope} abgelehnt: {count}, {what}.'},
    'sandbox-ai refused it.': {
        'en': 'sandbox-ai refused it.',
        'de': 'sandbox-ai hat es abgelehnt.'},
    'Mistral Vibe': {
        'en': 'Mistral Vibe',
        'de': 'Mistral Vibe'},
    "Mistral Vibe's show_thinking_nodes (display only)": {
        'en': "Mistral Vibe's show_thinking_nodes (display only)",
        'de': 'show_thinking_nodes von Mistral Vibe (nur die Anzeige)'},
    '--vibe-enable is for Mistral Vibe only.': {
        'en': '--vibe-enable is for Mistral Vibe only.',
        'de': '--vibe-enable gilt nur für Mistral Vibe.'},
    'Mistral Vibe: {features} turned on (their hosts open)': {
        'en': 'Mistral Vibe: {features} turned on (their hosts open)',
        'de': 'Mistral Vibe: {features} eingeschaltet (ihre Hosts offen)'},
    'ZCode': {
        'en': 'ZCode',
        'de': 'ZCode'},
    'ZCode has no setting for it that sandbox-ai can set: its terminal client shows or folds the thinking itself': {
        'en': 'ZCode has no setting for it that sandbox-ai can set: its terminal client shows or folds the thinking itself',
        'de': 'ZCode hat dafür keine Einstellung, die sandbox-ai setzen kann: sein Terminal-Client zeigt oder faltet das Denken selbst'},
    '--zcode-enable is for ZCode only.': {
        'en': '--zcode-enable is for ZCode only.',
        'de': '--zcode-enable gilt nur für ZCode.'},
    'ZCode: {features} turned on (their hosts open)': {
        'en': 'ZCode: {features} turned on (their hosts open)',
        'de': 'ZCode: {features} eingeschaltet (ihre Hosts offen)'},
    'works|via translation': {
        'en': 'works|via translation',
        'de': 'über Übersetzung'},
    'works|note, via translation': {
        'en': 'works|note, via translation',
        'de': 'mit Hinweis, über Übersetzung'},
    'translate|Automatic': {
        'en': 'translate|Automatic',
        'de': 'Automatisch'},
    'translate|Always': {
        'en': 'translate|Always',
        'de': 'Immer'},
    'translate|Never': {
        'en': 'translate|Never',
        'de': 'Nie'},
    'API translation': {
        'en': 'API translation',
        'de': 'API-Übersetzung'},
    "How Claude Code's Anthropic Messages API and Codex's Responses API reach this server. Automatic: the connection proxy translates them to Chat Completions where the server has no such API of its own, and passes them as they are where it has. Always: translate even then (a server whose own API works badly). Never: never (Claude Code and Codex then meet the server's own refusal where it lacks their API; the start says so and goes on). A start can choose another way (--llm-translate).": {
        'en': "How Claude Code's Anthropic Messages API and Codex's Responses API reach this server. Automatic: the connection proxy translates them to Chat Completions where the server has no such API of its own, and passes them as they are where it has. Always: translate even then (a server whose own API works badly). Never: never (Claude Code and Codex then meet the server's own refusal where it lacks their API; the start says so and goes on). A start can choose another way (--llm-translate).",
        'de': 'Wie die Anthropic-Messages-API von Claude Code und die Responses-API von Codex diesen Server erreichen. Automatisch: Der Verbindungs-Proxy übersetzt sie in Chat Completions, wo der Server keine solche API hat, und reicht sie unverändert durch, wo er sie hat. Immer: auch dann übersetzen (ein Server, dessen eigene API schlecht funktioniert). Nie: nie (Claude Code und Codex stoßen dann dort auf die Ablehnung des Servers, wo er ihre API nicht hat; der Start sagt es und läuft weiter). Ein Start kann einen anderen Weg wählen (--llm-translate).'},
    'The API translation is automatic, always or never.': {
        'en': 'The API translation is automatic, always or never.',
        'de': 'Die API-Übersetzung ist automatisch, immer oder nie.'},
    "The browser's display cannot be forwarded from {host}: {why}": {
        'en': "The browser's display cannot be forwarded from {host}: {why}",
        'de': 'Die Anzeige des Browsers lässt sich von {host} nicht weiterleiten: {why}'},
    "The connection to {host} that carries the browser's display ended": {
        'en': "The connection to {host} that carries the browser's display ended",
        'de': 'Die Verbindung zu {host}, die die Anzeige des Browsers trägt, ist beendet'},
    "The connection to {host} for the browser's display could not be made": {
        'en': "The connection to {host} for the browser's display could not be made",
        'de': 'Die Verbindung zu {host} für die Anzeige des Browsers kam nicht zustande'},
    "The connection to {host} for the browser's display is not there": {
        'en': "The connection to {host} for the browser's display is not there",
        'de': 'Die Verbindung zu {host} für die Anzeige des Browsers besteht nicht'},
    'Reconnect makes it again.': {
        'en': 'Reconnect makes it again.',
        'de': 'Neu verbinden baut sie neu auf.'},
    'ssh could not be started': {
        'en': 'ssh could not be started',
        'de': 'ssh ließ sich nicht starten'},
    'Its browser is on another host: its display keeps its size there (scaled to the view).': {
        'en': 'Its browser is on another host: its display keeps its size there (scaled to the view).',
        'de': 'Sein Browser läuft auf einem anderen Host: Seine Anzeige behält dort ihre Größe (sie wird an die Ansicht angepasst).'},
    'No new identity from here for a browser on another host: run it there (sandbox-ai tor new-identity).': {
        'en': 'No new identity from here for a browser on another host: run it there (sandbox-ai tor new-identity).',
        'de': 'Von hier gibt es keine neue Identität für einen Browser auf einem anderen Host: Führen Sie sie dort aus (sandbox-ai tor new-identity).'},
    "The sandbox-ai on {host} does not report its browser's display (an older version): update it (Hosts › Update sandbox-ai), then try again.": {
        'en': "The sandbox-ai on {host} does not report its browser's display (an older version): update it (Hosts › Update sandbox-ai), then try again.",
        'de': 'Das sandbox-ai auf {host} nennt die Anzeige seines Browsers nicht (eine ältere Version): Aktualisieren Sie es (Hosts › sandbox-ai aktualisieren) und versuchen Sie es dann erneut.'},
    "The browser's display of {host} is at a path that is not forwarded: {path}": {
        'en': "The browser's display of {host} is at a path that is not forwarded: {path}",
        'de': 'Die Anzeige des Browsers von {host} liegt an einem Pfad, der nicht weitergeleitet wird: {path}'},
    'Session HOST Shell in a tab of its own': {
        'en': 'Session HOST Shell in a tab of its own',
        'de': 'Session HOST Shell in einem eigenen Tab'},
    'Open as a tab of its own': {
        'en': 'Open as a tab of its own',
        'de': 'Als eigenen Tab öffnen'},
    'Show the agent': {
        'en': 'Show the agent',
        'de': 'Den Agenten zeigen'},
    'Show this shell': {
        'en': 'Show this shell',
        'de': 'Diese Shell zeigen'},
    'A shell in this tab still runs. End it?': {
        'en': 'A shell in this tab still runs. End it?',
        'de': 'Eine Shell in diesem Tab läuft noch. Beenden?'},
    'Shell on the host': {
        'en': 'Shell on the host',
        'de': 'Shell auf dem Host'},
    "Shell in the sandbox {number} of {name} - under the agent's rules": {
        'en': "Shell in the sandbox {number} of {name} - under the agent's rules",
        'de': 'Shell in der Sandbox {number} von {name} - unter den Regeln des Agenten'},
    'Shell in the sandbox {number} of {name}': {
        'en': 'Shell in the sandbox {number} of {name}',
        'de': 'Shell in der Sandbox {number} von {name}'},
    'Shell in the sandbox in a tab of its own': {
        'en': 'Shell in the sandbox in a tab of its own',
        'de': 'Shell in der Sandbox in einem eigenen Tab'},
    'Nine shells are open in this tab: close one first.': {
        'en': 'Nine shells are open in this tab: close one first.',
        'de': 'In diesem Tab sind neun Shells offen: Schließen Sie zuerst eine.'},
    "{host}: Shell in the sandbox (under the agent's rules): {name}": {
        'en': "{host}: Shell in the sandbox (under the agent's rules): {name}",
        'de': '{host}: Shell in der Sandbox (unter den Regeln des Agenten): {name}'},
    "In the sandbox of {name}, under the agent's rules: what sandbox-ai shell opens.": {
        'en': "In the sandbox of {name}, under the agent's rules: what sandbox-ai shell opens.",
        'de': 'In der Sandbox von {name}, unter den Regeln des Agenten: was sandbox-ai shell öffnet.'},
    "This shell runs in the sandbox, under the agent's rules.": {
        'en': "This shell runs in the sandbox, under the agent's rules.",
        'de': 'Diese Shell läuft in der Sandbox, unter den Regeln des Agenten.'},
    "{title}\nIt runs in the sandbox, under the agent's rules. Double click: its own window.": {
        'en': "{title}\nIt runs in the sandbox, under the agent's rules. Double click: its own window.",
        'de': '{title}\nSie läuft in der Sandbox, unter den Regeln des Agenten. Doppelklick: eigenes Fenster.'},
    'Host shell': {
        'en': 'Host shell',
        'de': 'Host-Shell'},
    'Host shell {number} of {name} - not sandboxed: {path}': {
        'en': 'Host shell {number} of {name} - not sandboxed: {path}',
        'de': 'Host-Shell {number} von {name} - nicht in der Sandbox: {path}'},
    'Click: show it. Right click: its commands. {keys}: the agent and its shells, one after the other': {
        'en': 'Click: show it. Right click: its commands. {keys}: the agent and its shells, one after the other',
        'de': 'Klick: zeigen. Rechtsklick: ihre Befehle. {keys}: der Agent und seine Shells, nacheinander'},
    'Host shell {number} of {name} - not sandboxed': {
        'en': 'Host shell {number} of {name} - not sandboxed',
        'de': 'Host-Shell {number} von {name} - nicht in der Sandbox'},
    'Project tabs on these pages': {
        'en': 'Project tabs on these pages',
        'de': 'Projekt-Tabs auf diesen Seiten'},
    'Restore the old pages': {
        'en': 'Restore the old pages',
        'de': 'Die alten Seiten wiederherstellen'},
    'Every page that had the project tabs before: Board, Sessions, Approvals, Connections, Statistics, File manager, Kits and Teams': {
        'en': 'Every page that had the project tabs before: Board, Sessions, Approvals, Connections, Statistics, File manager, Kits and Teams',
        'de': 'Jede Seite, die vorher die Projekt-Tabs hatte: Board, Sitzungen, Freigaben, Verbindungen, Statistik, Dateimanager, Kits & Plugins und Teams'},
    'Show the project tabs on this page': {
        'en': 'Show the project tabs on this page',
        'de': 'Die Projekt-Tabs auf dieser Seite zeigen'},
    'Hide the project tabs on this page': {
        'en': 'Hide the project tabs on this page',
        'de': 'Die Projekt-Tabs auf dieser Seite ausblenden'},
    'Dock': {
        'en': 'Dock',
        'de': 'Andocken'},
    'Undock': {
        'en': 'Undock',
        'de': 'Abdocken'},
    'Only for a window of its own': {
        'en': 'Only for a window of its own',
        'de': 'Nur für ein eigenes Fenster'},
    'Put this file into a tab of the Files page ({shortcut})': {
        'en': 'Put this file into a tab of the Files page ({shortcut})',
        'de': 'Diese Datei in einen Tab der Dateimanager-Seite legen ({shortcut})'},
    'Take this file out of its tab into a window of its own ({shortcut})': {
        'en': 'Take this file out of its tab into a window of its own ({shortcut})',
        'de': 'Diese Datei aus ihrem Tab in ein eigenes Fenster nehmen ({shortcut})'},
    ', {size} free on its disk': {
        'en': ', {size} free on its disk',
        'de': ', {size} frei auf dessen Platte'},
    'A folder of yours: you decide - the server sees it and nothing below it that is another file system (never /proc, /sys or another disk).': {
        'en': 'A folder of yours: you decide - the server sees it and nothing below it that is another file system (never /proc, /sys or another disk).',
        'de': 'Ein Ordner von Ihnen: Sie entscheiden - der Server sieht ihn, aber nichts darunter, was ein anderes Dateisystem ist (nie /proc, /sys oder eine andere Platte).'},
    'A folder...': {
        'en': 'A folder...',
        'de': 'Ein Ordner...'},
    'An empty folder made for this session that only the server sees (not in your sandbox).': {
        'en': 'An empty folder made for this session that only the server sees (not in your sandbox).',
        'de': 'Ein leerer Ordner, nur für diese Sitzung angelegt, den nur der Server sieht (nicht in Ihrer Sandbox).'},
    "An empty folder made for this session: the server has it as /work, you as /mcp/NAME. Copy there what the server shall work on; what it writes appears there. It sees nothing else of the project or the disk. Copies take space on the host's disk.": {
        'en': "An empty folder made for this session: the server has it as /work, you as /mcp/NAME. Copy there what the server shall work on; what it writes appears there. It sees nothing else of the project or the disk. Copies take space on the host's disk.",
        'de': 'Ein leerer Ordner, für diese Sitzung angelegt: Der Server hat ihn als /work, Sie als /mcp/NAME. Kopieren Sie dorthin, woran der Server arbeiten soll; was er schreibt, erscheint dort. Vom Projekt und von der Platte sieht er sonst nichts. Kopien belegen Platz auf der Platte des Hosts.'},
    "Each row: the server's container sees the folder of this machine in the field at the path its label names (read-only unless writable). Empty: /work is an exchange folder of the session (you have it as /mcp/NAME; copies take disk space), any other path a folder of its own.": {
        'en': "Each row: the server's container sees the folder of this machine in the field at the path its label names (read-only unless writable). Empty: /work is an exchange folder of the session (you have it as /mcp/NAME; copies take disk space), any other path a folder of its own.",
        'de': 'Jede Zeile: Der Container des Servers sieht den Ordner dieses Rechners im Feld unter dem Pfad der Beschriftung (nur lesend, außer beschreibbar). Leer: /work ist ein Austauschordner der Sitzung (Sie haben ihn als /mcp/NAME; Kopien belegen Platz), jeder andere Pfad ein eigener Ordner.'},
    "Each row: the server's container sees the folder of {host} in the field (… chooses one there) at the path its label names (read-only unless writable). Empty: /work is an exchange folder of the session (/mcp/NAME for the agent), any other path a folder of its own.": {
        'en': "Each row: the server's container sees the folder of {host} in the field (… chooses one there) at the path its label names (read-only unless writable). Empty: /work is an exchange folder of the session (/mcp/NAME for the agent), any other path a folder of its own.",
        'de': 'Jede Zeile: Der Container des Servers sieht den Ordner von {host} im Feld (… wählt dort einen) unter dem Pfad der Beschriftung (nur lesend, außer beschreibbar). Leer: /work ist ein Austauschordner der Sitzung (für den Agenten /mcp/NAME), jeder andere Pfad ein eigener Ordner.'},
    'Empty folder': {
        'en': 'Empty folder',
        'de': 'Leerer Ordner'},
    'Empty it': {
        'en': 'Empty it',
        'de': 'Leeren'},
    'Empty, only for the server': {
        'en': 'Empty, only for the server',
        'de': 'Leer, nur für den Server'},
    'Exchange folder': {
        'en': 'Exchange folder',
        'de': 'Austauschordner'},
    'Exchange folder (default)': {
        'en': 'Exchange folder (default)',
        'de': 'Austauschordner (Standard)'},
    'Folder /work for this board': {
        'en': 'Folder /work for this board',
        'de': 'Ordner /work für dieses Board'},
    'Folder /work now': {
        'en': 'Folder /work now',
        'de': 'Ordner /work jetzt'},
    "Folder for the server's /work": {
        'en': "Folder for the server's /work",
        'de': 'Ordner für das /work des Servers'},
    'Its /work': {
        'en': 'Its /work',
        'de': 'Sein /work'},
    'Opens the folder in the file manager': {
        'en': 'Opens the folder in the file manager',
        'de': 'Öffnet den Ordner im Dateimanager'},
    'Remove everything in {path}? The folder stays; what the server or you put there is gone.': {
        'en': 'Remove everything in {path}? The folder stays; what the server or you put there is gone.',
        'de': 'Alles in {path} entfernen? Der Ordner bleibt; was der Server oder Sie dort abgelegt haben, ist weg.'},
    "Removes what is in the folder (the server's and your copies); the folder itself stays": {
        'en': "Removes what is in the folder (the server's and your copies); the folder itself stays",
        'de': 'Entfernt, was im Ordner liegt (Dateien des Servers und Ihre Kopien); der Ordner selbst bleibt'},
    'The project': {
        'en': 'The project',
        'de': 'Das Projekt'},
    "The project: the start's first workspace is the server's /work.": {
        'en': "The project: the start's first workspace is the server's /work.",
        'de': 'Das Projekt: Der erste Arbeitsbereich des Starts ist das /work des Servers.'},
    "The server's /work": {
        'en': "The server's /work",
        'de': 'Das /work des Servers'},
    "The server's own": {
        'en': "The server's own",
        'de': 'Die des Servers'},
    "What the server has as /work in this board's starts (--mcp-mount): the exchange folder (empty, made for the session; you have it as /mcp/NAME), an empty folder only it sees, or the project. A folder of yours: --mcp-mount among the Other options.": {
        'en': "What the server has as /work in this board's starts (--mcp-mount): the exchange folder (empty, made for the session; you have it as /mcp/NAME), an empty folder only it sees, or the project. A folder of yours: --mcp-mount among the Other options.",
        'de': 'Was der Server in den Starts dieses Boards als /work hat (--mcp-mount): der Austauschordner (leer, für die Sitzung angelegt; Sie haben ihn als /mcp/NAME), ein leerer Ordner, den nur er sieht, oder das Projekt. Ein Ordner von Ihnen: --mcp-mount unter den weiteren Optionen.'},
    'What the server has as /work in this start: its own (by default the exchange folder: empty, you have it as /mcp/NAME in the sandbox), an empty folder only it sees, the project, or a folder of yours': {
        'en': 'What the server has as /work in this start: its own (by default the exchange folder: empty, you have it as /mcp/NAME in the sandbox), an empty folder only it sees, the project, or a folder of yours',
        'de': 'Was der Server in diesem Start als /work hat: sein eigenes (standardmäßig der Austauschordner: leer, Sie haben ihn als /mcp/NAME in der Sandbox), ein leerer Ordner, den nur er sieht, das Projekt oder ein Ordner von Ihnen'},
    'a folder on the machine the start runs on': {
        'en': 'a folder on the machine the start runs on',
        'de': 'ein Ordner auf dem Rechner, auf dem der Start läuft'},
    'at least ': {
        'en': 'at least ',
        'de': 'mindestens '},
    'default: an exchange folder of the session (the agent has it as /mcp/{name})': {
        'en': 'default: an exchange folder of the session (the agent has it as /mcp/{name})',
        'de': 'Standard: ein Austauschordner der Sitzung (der Agent hat ihn als /mcp/{name})'},
    'only the server sees it': {
        'en': 'only the server sees it',
        'de': 'nur der Server sieht ihn'},
    "the agent's {path}": {
        'en': "the agent's {path}",
        'de': 'beim Agenten {path}'},
    'a risky folder': {
        'en': 'a risky folder',
        'de': 'ein riskanter Ordner'},
    "An MCP server of the network egress-all now reaches the whole public internet, whatever its session's allow-list says: an agent that may reach one host can make it send anything anywhere. A server set to session keeps to its session. Running servers follow at their next connection.": {
        'en': "An MCP server of the network egress-all now reaches the whole public internet, whatever its session's allow-list says: an agent that may reach one host can make it send anything anywhere. A server set to session keeps to its session. Running servers follow at their next connection.",
        'de': 'Ein MCP-Server mit dem Netz egress-all erreicht jetzt das ganze öffentliche Internet, was auch immer die Allow-Liste seiner Sitzung sagt: Ein Agent, der einen Host erreichen darf, kann ihn alles überallhin senden lassen. Ein Server mit `session` bleibt bei seiner Sitzung. Laufende Server folgen bei ihrer nächsten Verbindung.'},
    'Check the names of their TLS connections': {
        'en': 'Check the names of their TLS connections',
        'de': 'Namen ihrer TLS-Verbindungen prüfen'},
    'Only for a server of the network egress-all or session': {
        'en': 'Only for a server of the network egress-all or session',
        'de': 'Nur für einen Server mit dem Netz `egress-all` oder `session`'},
    'TLS name check': {
        'en': 'TLS name check',
        'de': 'TLS-Namensprüfung'},
    'Where egress-all MCP servers may go': {
        'en': 'Where egress-all MCP servers may go',
        'de': 'Wohin MCP-Server mit egress-all dürfen'},
    'internet: the server reaches the whole public internet, whatever the allow-list of the session that uses it says - an agent that may reach one host can make it send anything anywhere. session keeps it to what the session may reach.': {
        'en': 'internet: the server reaches the whole public internet, whatever the allow-list of the session that uses it says - an agent that may reach one host can make it send anything anywhere. session keeps it to what the session may reach.',
        'de': 'internet: Der Server erreicht das ganze öffentliche Internet, was auch immer die Allow-Liste der Sitzung sagt, die ihn nutzt - ein Agent, der einen Host erreichen darf, kann ihn alles überallhin senden lassen. `session` hält ihn bei dem, was die Sitzung erreichen darf.'},
    'session (what its session may reach, whatever your default says)': {
        'en': 'session (what its session may reach, whatever your default says)',
        'de': '`session` (was seine Sitzung erreichen darf, was auch immer Ihr Standard sagt)'},
    'the whole public internet (a warning)': {
        'en': 'the whole public internet (a warning)',
        'de': 'das ganze öffentliche Internet (mit Warnung)'},
    'what its session may reach, a question for the rest (the default)': {
        'en': 'what its session may reach, a question for the rest (the default)',
        'de': 'was seine Sitzung erreichen darf, für den Rest eine Frage (Standard)'},
    'your default (Settings)': {
        'en': 'your default (Settings)',
        'de': 'Ihr Standard (Einstellungen)'},
    "egress-all: what the session may reach, the rest asked - or the internet where your default says so; session: the session's, always; internet: every public address (a warning); allowlist: its entry's hosts{hosts}; lan: your network too (a warning); targets: what you release; offline: no network": {
        'en': "egress-all: what the session may reach, the rest asked - or the internet where your default says so; session: the session's, always; internet: every public address (a warning); allowlist: its entry's hosts{hosts}; lan: your network too (a warning); targets: what you release; offline: no network",
        'de': 'egress-all: was die Sitzung erreichen darf, der Rest wird gefragt - oder das Internet, wo Ihr Standard es sagt; `session`: das der Sitzung, immer; internet: jede öffentliche Adresse (mit Warnung); allowlist: die Hosts seines Eintrags{hosts}; lan: auch Ihr Netz (mit Warnung); targets: was Sie freigeben; offline: kein Netzwerk'},
    'On: its TLS connections must name a host its session allows (SNI, or Host); others are refused and asked. Nothing is decrypted.': {
        'en': 'On: its TLS connections must name a host its session allows (SNI, or Host); others are refused and asked. Nothing is decrypted.',
        'de': 'An: Seine TLS-Verbindungen müssen einen Host nennen, den seine Sitzung erlaubt (SNI oder Host); andere werden abgelehnt und gefragt. Nichts wird entschlüsselt.'},
    "On: an MCP server's TLS connections must name (SNI, or Host) a host its session allows, else they are refused and asked about. Nothing is decrypted. Off (the default): they may name any host of a pinned address (mcp_tls_check in {path}).": {
        'en': "On: an MCP server's TLS connections must name (SNI, or Host) a host its session allows, else they are refused and asked about. Nothing is decrypted. Off (the default): they may name any host of a pinned address (mcp_tls_check in {path}).",
        'de': 'An: Die TLS-Verbindungen eines MCP-Servers müssen (SNI oder Host) einen Host nennen, den seine Sitzung erlaubt, sonst werden sie abgelehnt und gefragt. Nichts wird entschlüsselt. Aus (Standard): Sie dürfen jeden Host einer festgesetzten Adresse nennen (mcp_tls_check in {path}).'},
    'Working folder of the new session': {
        'en': 'Working folder of the new session',
        'de': 'Arbeitsordner der neuen Sitzung'},
    'The same folder, shared: {path}': {
        'en': 'The same folder, shared: {path}',
        'de': 'Derselbe Ordner, gemeinsam: {path}'},
    'The same folder, shared': {
        'en': 'The same folder, shared',
        'de': 'Derselbe Ordner, gemeinsam'},
    "Both agents then change the same files, and the project's .sandbox-ai.json is shared.": {
        'en': "Both agents then change the same files, and the project's .sandbox-ai.json is shared.",
        'de': 'Beide Agenten ändern dann dieselben Dateien, und die .sandbox-ai.json des Projekts ist gemeinsam.'},
    'A copy of its files in this folder:': {
        'en': 'A copy of its files in this folder:',
        'de': 'Eine Kopie ihrer Dateien in diesem Ordner:'},
    'The files are copied into the folder, which is made if it is not there (--with-workspace --folder)': {
        'en': 'The files are copied into the folder, which is made if it is not there (--with-workspace --folder)',
        'de': 'Die Dateien werden in den Ordner kopiert, der angelegt wird, wenn er fehlt (--with-workspace --folder)'},
    'Another folder, nothing is copied:': {
        'en': 'Another folder, nothing is copied:',
        'de': 'Ein anderer Ordner, nichts wird kopiert:'},
    'The new session works in that folder as it is; it is made if it is not there (--folder)': {
        'en': 'The new session works in that folder as it is; it is made if it is not there (--folder)',
        'de': 'Die neue Sitzung arbeitet in diesem Ordner, wie er ist; er wird angelegt, wenn er fehlt (--folder)'},
    'Folder of the copy': {
        'en': 'Folder of the copy',
        'de': 'Ordner der Kopie'},
    'The other folder': {
        'en': 'The other folder',
        'de': 'Der andere Ordner'},
    'This folder is not there: it is made first.': {
        'en': 'This folder is not there: it is made first.',
        'de': 'Dieser Ordner ist nicht da: er wird zuerst angelegt.'},
    'Choose the folder the new session works in (an absolute path).': {
        'en': 'Choose the folder the new session works in (an absolute path).',
        'de': 'Wählen Sie den Ordner, in dem die neue Sitzung arbeitet (ein absoluter Pfad).'},
    'A folder that is not there is made when it starts.': {
        'en': 'A folder that is not there is made when it starts.',
        'de': 'Ein Ordner, der fehlt, wird beim Start angelegt.'},
    "It works in the same folders: their files and the project's .sandbox-ai.json are shared.": {
        'en': "It works in the same folders: their files and the project's .sandbox-ai.json are shared.",
        'de': 'Sie arbeitet in denselben Ordnern: ihre Dateien und die .sandbox-ai.json des Projekts sind gemeinsam.'},
    "A second session from this one's state: its configuration and a copy of its HOME (conversation, memory, checkpoints); each goes on alone. In the same folder (below) its files, .sandbox-ai.json and the project's approvals are shared. A running session pauses for the snapshot.": {
        'en': "A second session from this one's state: its configuration and a copy of its HOME (conversation, memory, checkpoints); each goes on alone. In the same folder (below) its files, .sandbox-ai.json and the project's approvals are shared. A running session pauses for the snapshot.",
        'de': 'Eine zweite Sitzung aus dem Stand dieser: ihre Konfiguration und eine Kopie ihres HOME (Unterhaltung, Memory, Checkpoints); jede macht allein weiter. Im selben Ordner (unten) sind Dateien, .sandbox-ai.json und Freigaben des Projekts geteilt. Eine laufende Sitzung hält für den Schnappschuss an.'},
    "Memory: {count} files copied as the session's own memory (the project's stays as it is)": {
        'en': "Memory: {count} files copied as the session's own memory (the project's stays as it is)",
        'de': 'Gedächtnis: {count} Dateien als eigenes Gedächtnis der Sitzung kopiert (das des Projekts bleibt, wie es ist)'},
    "Board of {name}: the options this session starts with (kept in the session itself - the project's board is another one).": {
        'en': "Board of {name}: the options this session starts with (kept in the session itself - the project's board is another one).",
        'de': 'Board von {name}: die Optionen, mit denen diese Sitzung startet (in der Sitzung selbst gespeichert - das Board des Projekts ist ein anderes).'},
    "A change here is the board's own until Apply writes it into the project file; the session keeps the options it has saved.": {
        'en': "A change here is the board's own until Apply writes it into the project file; the session keeps the options it has saved.",
        'de': 'Eine Änderung hier gehört nur diesem Board, bis Übernehmen sie in die Projektdatei schreibt; die Sitzung behält die Optionen, die sie gespeichert hat.'},
    'The saved board of {folder}: {name} has a board of its own.': {
        'en': 'The saved board of {folder}: {name} has a board of its own.',
        'de': 'Das gespeicherte Board von {folder}: {name} hat ein eigenes Board.'},
    'This is the board of {name}: Save writes it into the project file of {folder} - the saved board is replaced; every session keeps the options it has saved.': {
        'en': 'This is the board of {name}: Save writes it into the project file of {folder} - the saved board is replaced; every session keeps the options it has saved.',
        'de': 'Dies ist das Board von {name}: Speichern schreibt es in die Projektdatei von {folder} - das gespeicherte Board wird ersetzt; jede Sitzung behält die Optionen, die sie gespeichert hat.'},
    "Open in the session's browser": {
        'en': "Open in the session's browser",
        'de': 'Im Browser der Sitzung öffnen'},
    'In the browser of the running session whose workspace holds it: the session sees the file read-only': {
        'en': 'In the browser of the running session whose workspace holds it: the session sees the file read-only',
        'de': 'Im Browser der laufenden Sitzung, in deren Arbeitsordner die Datei liegt: Die Sitzung sieht sie nur lesbar'},
    'In your own browser, outside the sandbox; a page runs there with your profile': {
        'en': 'In your own browser, outside the sandbox; a page runs there with your profile',
        'de': 'In Ihrem eigenen Browser, außerhalb der Sandbox; eine Seite läuft dort mit Ihrem Profil'},
    'Choose one file (a folder or a link is not opened in the browser)': {
        'en': 'Choose one file (a folder or a link is not opened in the browser)',
        'de': 'Eine Datei wählen (ein Ordner oder ein Link wird nicht im Browser geöffnet)'},
    'Choose one file (a folder or a link is not opened)': {
        'en': 'Choose one file (a folder or a link is not opened)',
        'de': 'Eine Datei wählen (ein Ordner oder ein Link wird nicht geöffnet)'},
    "Only for a file of this computer: a remote system's file is in no session's workspace here": {
        'en': "Only for a file of this computer: a remote system's file is in no session's workspace here",
        'de': 'Nur für eine Datei dieses Rechners: Die Datei eines entfernten Systems liegt hier in keinem Arbeitsordner einer Sitzung'},
    'Only for a file in a workspace of a running session on this computer': {
        'en': 'Only for a file in a workspace of a running session on this computer',
        'de': 'Nur für eine Datei im Arbeitsordner einer laufenden Sitzung auf diesem Rechner'},
    "Several running sessions have this folder as a workspace. Which session's browser opens {name}?": {
        'en': "Several running sessions have this folder as a workspace. Which session's browser opens {name}?",
        'de': 'Mehrere laufende Sitzungen haben diesen Ordner als Arbeitsordner. In welchem Browser einer Sitzung soll {name} geöffnet werden?'},
    '{start} has no browser, and this run cannot take one while it runs: restart the session with its browser (Sessions page, Browser).': {
        'en': '{start} has no browser, and this run cannot take one while it runs: restart the session with its browser (Sessions page, Browser).',
        'de': '{start} hat keinen Browser, und dieser Lauf kann im Betrieb keinen aufnehmen: Starten Sie die Sitzung mit ihrem Browser neu (Seite Sitzungen, Browser).'},
    '{start} has no browser yet. Start its browser now - one that only you drive, beside the agent on its network - and open the file in it?': {
        'en': '{start} has no browser yet. Start its browser now - one that only you drive, beside the agent on its network - and open the file in it?',
        'de': '{start} hat noch keinen Browser. Jetzt dessen Browser starten - einen, den nur Sie steuern, neben dem Agenten in dessen Netz - und die Datei darin öffnen?'},
    'Start its browser and open the file': {
        'en': 'Start its browser and open the file',
        'de': 'Browser starten und die Datei öffnen'},
    'Start the browser of {name}? You drive it; the agent reaches nothing of it.': {
        'en': 'Start the browser of {name}? You drive it; the agent reaches nothing of it.',
        'de': 'Den Browser von {name} starten? Nur Sie steuern ihn; der Agent erreicht nichts davon.'},
    'Opening {name} in the browser of {start}…': {
        'en': 'Opening {name} in the browser of {start}…',
        'de': '{name} wird im Browser von {start} geöffnet…'},
    '{why}\n\nStop its browser and start it again now? Its open pages go, and with a fresh profile its cookies and history.': {
        'en': '{why}\n\nStop its browser and start it again now? Its open pages go, and with a fresh profile its cookies and history.',
        'de': '{why}\n\nDen Browser jetzt stoppen und neu starten? Seine offenen Seiten gehen verloren, bei einem frischen Profil auch Cookies und Verlauf.'},
    'Stop it, start it again and open the file': {
        'en': 'Stop it, start it again and open the file',
        'de': 'Stoppen, neu starten und die Datei öffnen'},
    'Only what a browser shows: a page, image, PDF, text, sound or video - the system would run or install anything else': {
        'en': 'Only what a browser shows: a page, image, PDF, text, sound or video - the system would run or install anything else',
        'de': 'Nur was ein Browser zeigt: Seite, Bild, PDF, Text, Ton oder Video - alles andere würde das System ausführen oder installieren'},
    'An executable file (or one with a set-ID bit) is not handed to the system': {
        'en': 'An executable file (or one with a set-ID bit) is not handed to the system',
        'de': 'Eine ausführbare Datei (oder eine mit Set-ID-Bit) wird nicht an das System übergeben'},
    '{name} was not opened: only a plain file of a kind a browser shows is handed to the system.': {
        'en': '{name} was not opened: only a plain file of a kind a browser shows is handed to the system.',
        'de': '{name} wurde nicht geöffnet: Nur eine einfache Datei einer Art, die ein Browser zeigt, wird an das System übergeben.'},
    'A remote file is copied first, and this one is larger than {limit} MiB': {
        'en': 'A remote file is copied first, and this one is larger than {limit} MiB',
        'de': 'Eine entfernte Datei wird zuerst kopiert, und diese ist größer als {limit} MiB'},
    'Copying {name} to a private folder first…': {
        'en': 'Copying {name} to a private folder first…',
        'de': '{name} wird zuerst in einen privaten Ordner kopiert…'},
    '{name} was not opened: it could not be copied to a private folder (a plain file of at most {limit} MiB is).': {
        'en': '{name} was not opened: it could not be copied to a private folder (a plain file of at most {limit} MiB is).',
        'de': '{name} wurde nicht geöffnet: Es ließ sich nicht in einen privaten Ordner kopieren (eine einfache Datei bis {limit} MiB schon).'},
    'The system did not open {name}.': {
        'en': 'The system did not open {name}.',
        'de': 'Das System hat {name} nicht geöffnet.'},
    '{name} opened in your normal browser, outside the sandbox: a page runs there with your own profile.': {
        'en': '{name} opened in your normal browser, outside the sandbox: a page runs there with your own profile.',
        'de': '{name} wurde in Ihrem normalen Browser geöffnet, außerhalb der Sandbox: Eine Seite läuft dort mit Ihrem eigenen Profil.'},
    "{name} opened with your system's program for it.": {
        'en': "{name} opened with your system's program for it.",
        'de': '{name} wurde mit dem Programm Ihres Systems dafür geöffnet.'},
    '(A copy: what the file loads from its folder is not beside it.)': {
        'en': '(A copy: what the file loads from its folder is not beside it.)',
        'de': '(Eine Kopie: Was die Datei aus ihrem Ordner lädt, liegt nicht daneben.)'},
    'as of {age}': {
        'en': 'as of {age}',
        'de': 'Stand: {age}'},
    'No usage limits seen yet. Use an agent or an API once - the connection proxy reads the limits out of the answers - or allow polling in Settings > Usage limits.': {
        'en': 'No usage limits seen yet. Use an agent or an API once - the connection proxy reads the limits out of the answers - or allow polling in Settings > Usage limits.',
        'de': 'Noch keine Nutzungslimits gesehen. Nutzen Sie einmal einen Agenten oder eine API - der Verbindungs-Proxy liest die Limits aus den Antworten - oder erlauben Sie das Abfragen unter Einstellungen > Nutzungslimits.'},
    'under 1 min': {
        'en': 'under 1 min',
        'de': 'unter 1 min'},
    '{days} d': {
        'en': '{days} d',
        'de': '{days} d'},
    '{remaining} of {limit} left': {
        'en': '{remaining} of {limit} left',
        'de': 'noch {remaining} von {limit}'},
    '{remaining} left': {
        'en': '{remaining} left',
        'de': 'noch {remaining}'},
    'resets in {duration}': {
        'en': 'resets in {duration}',
        'de': 'Reset in {duration}'},
    'Usage limit: {what}': {
        'en': 'Usage limit: {what}',
        'de': 'Nutzungslimit: {what}'},
    'reset time unknown': {
        'en': 'reset time unknown',
        'de': 'Reset-Zeit unbekannt'},
    'has reset ({time})': {
        'en': 'has reset ({time})',
        'de': 'zurückgesetzt ({time})'},
    'Per minute (refills as it is used): {items}': {
        'en': 'Per minute (refills as it is used): {items}',
        'de': 'Pro Minute (füllt sich beim Verbrauch wieder auf): {items}'},
    'No daily, weekly or monthly allowance reported for this account.': {
        'en': 'No daily, weekly or monthly allowance reported for this account.',
        'de': 'Für dieses Konto wurde kein Tages-, Wochen- oder Monatskontingent gemeldet.'},
    'not a list of limits': {
        'en': 'not a list of limits',
        'de': 'keine Liste von Limits'},
    'Read the limits again now (sandbox-ai llm limits)': {
        'en': 'Read the limits again now (sandbox-ai llm limits)',
        'de': 'Die Limits jetzt neu lesen (sandbox-ai llm limits)'},
    'Copy the bars as text (what sandbox-ai llm limits prints)': {
        'en': 'Copy the bars as text (what sandbox-ai llm limits prints)',
        'de': 'Die Balken als Text kopieren (was sandbox-ai llm limits ausgibt)'},
    'Could not read the usage limits again: {error}': {
        'en': 'Could not read the usage limits again: {error}',
        'de': 'Die Nutzungslimits konnten nicht erneut gelesen werden: {error}'},
    'Usage limits - click to open': {
        'en': 'Usage limits - click to open',
        'de': 'Nutzungslimits - ein Klick öffnet sie'},
    'just now': {
        'en': 'just now',
        'de': 'gerade eben'},
    'Used so far: USD {usd}': {
        'en': 'Used so far: USD {usd}',
        'de': 'Bisher verbraucht: USD {usd}'},
    "When the connection proxy last read this account's limits out of an answer, or an allowed poll asked: a reading of an account that is not in use is as old as its last use.": {
        'en': "When the connection proxy last read this account's limits out of an answer, or an allowed poll asked: a reading of an account that is not in use is as old as its last use.",
        'de': 'Wann der Verbindungs-Proxy die Limits dieses Kontos zuletzt aus einer Antwort gelesen hat oder eine erlaubte Abfrage sie erfragt hat: Die Messung eines Kontos, das nicht benutzt wird, ist so alt wie seine letzte Nutzung.'},
    'How much of its allowance each plan and API key has left, per window (5 hours, weekly, daily, monthly): when it resets and how old the reading is. The bar is green, orange at 30 % left or less and red at 5 % or less (Settings > Usage limits can show the share used instead).': {
        'en': 'How much of its allowance each plan and API key has left, per window (5 hours, weekly, daily, monthly): when it resets and how old the reading is. The bar is green, orange at 30 % left or less and red at 5 % or less (Settings > Usage limits can show the share used instead).',
        'de': 'Wie viel jeder Plan und API-Schlüssel je Zeitfenster (5 Stunden, wöchentlich, täglich, monatlich) noch übrig hat, wann es zurückgesetzt wird und wie alt die Messung ist. Der Balken ist grün, orange ab 30 % übrig und rot ab 5 % (Einstellungen > Nutzungslimits kann stattdessen den verbrauchten Anteil zeigen).'},
    'Could not read the usage limits: {error}': {
        'en': 'Could not read the usage limits: {error}',
        'de': 'Die Nutzungslimits konnten nicht gelesen werden: {error}'},
    'Reading the usage limits…': {
        'en': 'Reading the usage limits…',
        'de': 'Nutzungslimits werden gelesen…'},
    '{name}: no limits seen yet. Use it once, or allow polling for it in Settings > Usage limits.': {
        'en': '{name}: no limits seen yet. Use it once, or allow polling for it in Settings > Usage limits.',
        'de': '{name}: Noch keine Limits gesehen. Einmal nutzen oder das Abfragen dafür unter Einstellungen > Nutzungslimits erlauben.'},
    '{name}: no limits seen yet. Use it once.': {
        'en': '{name}: no limits seen yet. Use it once.',
        'de': '{name}: Noch keine Limits gesehen. Einmal nutzen.'},
    'may be out of date': {
        'en': 'may be out of date',
        'de': 'kann veraltet sein'},
    'Poll now': {
        'en': 'Poll now',
        'de': 'Jetzt abfragen'},
    'Asking the providers you allowed now…': {
        'en': 'Asking the providers you allowed now…',
        'de': 'Die erlaubten Anbieter werden jetzt abgefragt…'},
    'Nothing is allowed to be asked yet: allow LLM servers, a plan login or an admin key in Settings > Usage limits first.': {
        'en': 'Nothing is allowed to be asked yet: allow LLM servers, a plan login or an admin key in Settings > Usage limits first.',
        'de': 'Es ist noch nichts zum Abfragen erlaubt: Erlauben Sie zuerst LLM-Server, eine Plan-Anmeldung oder einen Admin-Schlüssel unter Einstellungen > Nutzungslimits.'},
    'Ask the providers you allowed now (sandbox-ai llm limits --poll): {names}': {
        'en': 'Ask the providers you allowed now (sandbox-ai llm limits --poll): {names}',
        'de': 'Die erlaubten Anbieter jetzt abfragen (sandbox-ai llm limits --poll): {names}'},
    'Could not poll the usage limits: {error}': {
        'en': 'Could not poll the usage limits: {error}',
        'de': 'Die Nutzungslimits konnten nicht abgefragt werden: {error}'},
    'Nothing was asked: nothing is allowed to be polled (Settings > Usage limits).': {
        'en': 'Nothing was asked: nothing is allowed to be polled (Settings > Usage limits).',
        'de': 'Es wurde nichts abgefragt: Es ist nichts zum Abfragen erlaubt (Einstellungen > Nutzungslimits).'},
    'Asked now: {report}': {
        'en': 'Asked now: {report}',
        'de': 'Jetzt abgefragt: {report}'},
    'unreadable usage limits from this host': {
        'en': 'unreadable usage limits from this host',
        'de': 'unlesbare Nutzungslimits von diesem Host'},
    "This host's sandbox-ai is too old to poll (needs {version}).": {
        'en': "This host's sandbox-ai is too old to poll (needs {version}).",
        'de': 'Das sandbox-ai dieses Hosts ist zu alt zum Abfragen (braucht {version}).'},
    'Usage limits on {host} - click to open': {
        'en': 'Usage limits on {host} - click to open',
        'de': 'Nutzungslimits auf {host} - ein Klick öffnet sie'},
    '{kind}: ': {
        'en': '{kind}: ',
        'de': '{kind}: '},
    '{kind}, on this computer': {
        'en': '{kind}, on this computer',
        'de': '{kind}, auf diesem Computer'},
    '{kind}, on {host} (a cloud)': {
        'en': '{kind}, on {host} (a cloud)',
        'de': '{kind}, auf {host} (eine Cloud)'},
    '{kind}, on {host} (a server)': {
        'en': '{kind}, on {host} (a server)',
        'de': '{kind}, auf {host} (ein Server)'},
    'Shell in the sandbox': {
        'en': 'Shell in the sandbox',
        'de': 'Shell in der Sandbox'},
    'Icon of its tabs': {
        'en': 'Icon of its tabs',
        'de': 'Symbol seiner Tabs'},
    'Automatic (by its address)': {
        'en': 'Automatic (by its address)',
        'de': 'Automatisch (nach seiner Adresse)'},
    'Server (a machine of the local network)': {
        'en': 'Server (a machine of the local network)',
        'de': 'Server (ein Rechner im lokalen Netz)'},
    'Cloud (a machine on the internet)': {
        'en': 'Cloud (a machine on the internet)',
        'de': 'Cloud (ein Rechner im Internet)'},
    'Behind the icon of a tab that runs on this host: a server or a cloud. Automatic goes by its address: a private, Tailscale or local-network address, a name of the local network or a bare hostname is a server, a public address or a public name a cloud.': {
        'en': 'Behind the icon of a tab that runs on this host: a server or a cloud. Automatic goes by its address: a private, Tailscale or local-network address, a name of the local network or a bare hostname is a server, a public address or a public name a cloud.',
        'de': 'Hinter dem Symbol eines Tabs, der auf diesem Host läuft: ein Server oder eine Cloud. Automatisch richtet sich nach seiner Adresse: eine private Adresse, eine Tailscale- oder Adresse des lokalen Netzes, ein Name des lokalen Netzes oder ein einfacher Hostname ist ein Server, eine öffentliche Adresse oder ein öffentlicher Name eine Cloud.'},
    'Ended {when}': {
        'en': 'Ended {when}',
        'de': 'Beendet {when}'},
    '(when: not recorded)': {
        'en': '(when: not recorded)',
        'de': '(wann: nicht aufgezeichnet)'},
    "The agent's last commands (its transcript):": {
        'en': "The agent's last commands (its transcript):",
        'de': 'Die letzten Befehle des Agenten (sein Verlauf):'},
    'Its last errors (supervisor.log):': {
        'en': 'Its last errors (supervisor.log):',
        'de': 'Seine letzten Fehler (supervisor.log):'},
    'What to do: {help}': {
        'en': 'What to do: {help}',
        'de': 'Was tun: {help}'},
    'Session folder': {
        'en': 'Session folder',
        'de': 'Sitzungsordner'},
    'Session folder: {path}': {
        'en': 'Session folder: {path}',
        'de': 'Sitzungsordner: {path}'},
    'Copy session folder path': {
        'en': 'Copy session folder path',
        'de': 'Pfad des Sitzungsordners kopieren'},
    'Copy session folder path (on {host})': {
        'en': 'Copy session folder path (on {host})',
        'de': 'Pfad des Sitzungsordners kopieren (auf {host})'},
    '--model and --llm: name the model in --llm NAME:MODEL instead': {
        'en': '--model and --llm: name the model in --llm NAME:MODEL instead',
        'de': '--model und --llm: Nennen Sie das Modell stattdessen in --llm NAME:MODEL'},
    '--auth-from-session: {agent} has no login sandbox-ai takes from a session (only {takes})': {
        'en': '--auth-from-session: {agent} has no login sandbox-ai takes from a session (only {takes})',
        'de': '--auth-from-session: {agent} hat keine Anmeldung, die sandbox-ai aus einer Sitzung übernimmt (nur {takes})'},
    "--copy-auth: {agent} has no login of its own to copy (nothing of the host's {agent} is copied in); give it a key with --api-key HOST=NAME, or a model server with --llm": {
        'en': "--copy-auth: {agent} has no login of its own to copy (nothing of the host's {agent} is copied in); give it a key with --api-key HOST=NAME, or a model server with --llm",
        'de': '--copy-auth: {agent} hat keine eigene Anmeldung zum Kopieren (vom {agent} des Hosts wird nichts kopiert); geben Sie ihm einen Schlüssel mit --api-key HOST=NAME oder einen Modellserver mit --llm'},
    '{agent} has no login sandbox-ai takes from a session (only {takes})': {
        'en': '{agent} has no login sandbox-ai takes from a session (only {takes})',
        'de': '{agent} hat keine Anmeldung, die sandbox-ai aus einer Sitzung übernimmt (nur {takes})'},
    '{agent} has no login of its own: give it a model with an LLM server (Model beside the agent) or an API key (--api-key HOST=NAME on the agent part).': {
        'en': '{agent} has no login of its own: give it a model with an LLM server (Model beside the agent) or an API key (--api-key HOST=NAME on the agent part).',
        'de': '{agent} hat keine eigene Anmeldung: Geben Sie ihm ein Modell mit einem LLM-Server (Modell neben dem Agenten) oder einem API-Schlüssel (--api-key HOST=NAME am Agenten-Teil).'},
    # == What a question's host is: a label beside it (host_kinds.json, 2026-12-16) ==
    'kind|telemetry': {
        'en': 'kind|telemetry',
        'de': 'Telemetrie'},
    'kind|analytics': {
        'en': 'kind|analytics',
        'de': 'Analyse'},
    'kind|crash reporting': {
        'en': 'kind|crash reporting',
        'de': 'Absturzberichte'},
    'kind|ads': {
        'en': 'kind|ads',
        'de': 'Werbung'},
    'kind|tracker': {
        'en': 'kind|tracker',
        'de': 'Tracker'},
    'kind|model provider': {
        'en': 'kind|model provider',
        'de': 'Modellanbieter'},
    'kind|package registry': {
        'en': 'kind|package registry',
        'de': 'Paket-Registry'},
    'kind|code host': {
        'en': 'kind|code host',
        'de': 'Code-Hosting'},
    'kind|CDN': {
        'en': 'kind|CDN',
        'de': 'CDN'},
    'kind|OS update': {
        'en': 'kind|OS update',
        'de': 'Systemupdate'},
    'kind|sign-in': {
        'en': 'kind|sign-in',
        'de': 'Anmeldung'},
    'kind|web search API': {
        'en': 'kind|web search API',
        'de': 'Websuche-API'},
    "Shells, file managers and panes of {name}: a shell in the sandbox (under the agent's rules) or on the host (outside it, with all your rights), the file manager at /work or HOME ({keys}: this menu; {switch}: the agent and its shells, one after the other)": {
        'en': "Shells, file managers and panes of {name}: a shell in the sandbox (under the agent's rules) or on the host (outside it, with all your rights), the file manager at /work or HOME ({keys}: this menu; {switch}: the agent and its shells, one after the other)",
        'de': 'Shells, Dateimanager und Bereiche von {name}: eine Shell in der Sandbox (unter den Regeln des Agenten) oder auf dem Host (außerhalb, mit allen Ihren Rechten), der Dateimanager in /work oder im HOME ({keys}: dieses Menü; {switch}: der Agent und seine Shells nacheinander)'},
    'Shells, file managers and panes': {
        'en': 'Shells, file managers and panes',
        'de': 'Shells, Dateimanager und Bereiche'},
    "Opens `sandbox-ai shell` for this session inside this tab: in the sandbox, under the agent's rules": {
        'en': "Opens `sandbox-ai shell` for this session inside this tab: in the sandbox, under the agent's rules",
        'de': 'Öffnet `sandbox-ai shell` für diese Sitzung in diesem Tab: in der Sandbox, unter den Regeln des Agenten'},
    'Opens a shell on the host inside this tab: outside the sandbox, with all your rights': {
        'en': 'Opens a shell on the host inside this tab: outside the sandbox, with all your rights',
        'de': 'Öffnet eine Shell auf dem Host in diesem Tab: außerhalb der Sandbox, mit allen Ihren Rechten'},
    'File manager: /work': {
        'en': 'File manager: /work',
        'de': 'Dateimanager: /work'},
    'File manager: ~/': {
        'en': 'File manager: ~/',
        'de': 'Dateimanager: ~/'},
    "The file manager at the session's /work (its first workspace)": {
        'en': "The file manager at the session's /work (its first workspace)",
        'de': 'Der Dateimanager in /work der Sitzung (ihr erster Arbeitsbereich)'},
    "The file manager at the session's HOME": {
        'en': "The file manager at the session's HOME",
        'de': 'Der Dateimanager im HOME der Sitzung'},
    'No file manager: {why}': {
        'en': 'No file manager: {why}',
        'de': 'Kein Dateimanager: {why}'},
    "Only a session's terminal and its shells can be split": {
        'en': "Only a session's terminal and its shells can be split",
        'de': 'Nur das Terminal einer Sitzung und ihre Shells lassen sich teilen'},
    '{count} panes are open here: close one first.': {
        'en': '{count} panes are open here: close one first.',
        'de': 'Hier sind {count} Bereiche offen: Schließen Sie zuerst einen.'},
    'No pane: {why}': {
        'en': 'No pane: {why}',
        'de': 'Kein Bereich: {why}'},
    'Split right': {
        'en': 'Split right',
        'de': 'Rechts teilen'},
    'Split down': {
        'en': 'Split down',
        'de': 'Unten teilen'},
    'Split right with a shell on the host': {
        'en': 'Split right with a shell on the host',
        'de': 'Rechts teilen mit einer Shell auf dem Host'},
    'Split down with a shell on the host': {
        'en': 'Split down with a shell on the host',
        'de': 'Unten teilen mit einer Shell auf dem Host'},
    'A shell in the sandbox of this session beside this pane ({keys})': {
        'en': 'A shell in the sandbox of this session beside this pane ({keys})',
        'de': 'Eine Shell in der Sandbox dieser Sitzung neben diesem Bereich ({keys})'},
    'A shell in the sandbox of this session below this pane ({keys})': {
        'en': 'A shell in the sandbox of this session below this pane ({keys})',
        'de': 'Eine Shell in der Sandbox dieser Sitzung unter diesem Bereich ({keys})'},
    'A shell on the host, outside the sandbox, with all your rights, in a new pane': {
        'en': 'A shell on the host, outside the sandbox, with all your rights, in a new pane',
        'de': 'Eine Shell auf dem Host, außerhalb der Sandbox, mit allen Ihren Rechten, in einem neuen Bereich'},
    'Close pane': {
        'en': 'Close pane',
        'de': 'Bereich schließen'},
    'Ends the command of this pane and closes it ({keys})': {
        'en': 'Ends the command of this pane and closes it ({keys})',
        'de': 'Beendet den Befehl dieses Bereichs und schließt ihn ({keys})'},
    'The command in this pane still runs. End it?': {
        'en': 'The command in this pane still runs. End it?',
        'de': 'Der Befehl in diesem Bereich läuft noch. Beenden?'},
    'This terminal has no other panes: close the tab': {
        'en': 'This terminal has no other panes: close the tab',
        'de': 'Dieses Terminal hat keine weiteren Bereiche: Schließen Sie den Tab'},
    "The session's own terminal: close the tab, or the panes beside it": {
        'en': "The session's own terminal: close the tab, or the panes beside it",
        'de': 'Das eigene Terminal der Sitzung: Schließen Sie den Tab oder die Bereiche daneben'},
    'No request filtering (--pentest-all)': {
        'en': 'No request filtering (--pentest-all)',
        'de': 'Keine Anfragefilterung (--pentest-all)'},
    'Pentest: no request filtering (everything allowed)': {
        'en': 'Pentest: no request filtering (everything allowed)',
        'de': 'Pentest: keine Anfragefilterung (alles erlaubt)'},
    'One switch, no question: every restriction of the connection proxy is lifted; each request still goes through it and is logged. Which targets the run reaches stays as it is. The same as --pentest-all; off takes the profile off, your own choices stay.': {
        'en': 'One switch, no question: every restriction of the connection proxy is lifted; each request still goes through it and is logged. Which targets the run reaches stays as it is. The same as --pentest-all; off takes the profile off, your own choices stay.',
        'de': 'Ein Schalter, keine Rückfrage: jede Beschränkung des Verbindungs-Proxys ist aufgehoben; jede Anfrage geht weiter durch ihn und wird protokolliert. Welche Ziele der Lauf erreicht, bleibt, wie es ist. Dasselbe wie --pentest-all; aus nimmt das Profil weg, Ihre eigenen Entscheidungen bleiben.'},
    'A choice of a placeholder is a label and one option without a value (or none), not a refused one.': {
        'en': 'A choice of a placeholder is a label and one option without a value (or none), not a refused one.',
        'de': 'Eine Auswahl eines Platzhalters ist eine Beschriftung und eine Option ohne Wert (oder keine), keine abgelehnte.'},
    'With it: no request filtering (--pentest-all).': {
        'en': 'With it: no request filtering (--pentest-all).',
        'de': 'Dazu: keine Anfragefilterung (--pentest-all).'},
    "The profile is applied without lifting the proxy's restrictions.": {
        'en': "The profile is applied without lifting the proxy's restrictions.",
        'de': 'Das Profil ist angewendet, ohne die Beschränkungen des Proxys aufzuheben.'},
    'Done: no request filtering - every restriction of the connection proxy is lifted; each request is logged. Which targets the run reaches stays as it is.': {
        'en': 'Done: no request filtering - every restriction of the connection proxy is lifted; each request is logged. Which targets the run reaches stays as it is.',
        'de': 'Erledigt: keine Anfragefilterung - jede Beschränkung des Verbindungs-Proxys ist aufgehoben; jede Anfrage wird protokolliert. Welche Ziele der Lauf erreicht, bleibt, wie es ist.'},
    'Done: no request filtering for {scope} - every restriction of the connection proxy is lifted there; each request is logged. Which targets the run reaches stays as it is.': {
        'en': 'Done: no request filtering for {scope} - every restriction of the connection proxy is lifted there; each request is logged. Which targets the run reaches stays as it is.',
        'de': 'Erledigt: keine Anfragefilterung für {scope} - jede Beschränkung des Verbindungs-Proxys ist dort aufgehoben; jede Anfrage wird protokolliert. Welche Ziele der Lauf erreicht, bleibt, wie es ist.'},
    'sandbox-ai artex console gave no usable answer.': {
        'en': 'sandbox-ai artex console gave no usable answer.',
        'de': 'sandbox-ai artex console gab keine verwendbare Antwort.'},
    "its console on its host's 127.0.0.1, once it started": {
        'en': "its console on its host's 127.0.0.1, once it started",
        'de': 'seine Konsole auf 127.0.0.1 seines Hosts, sobald es gestartet ist'},
    "its console on this computer's 127.0.0.1:{port}": {
        'en': "its console on this computer's 127.0.0.1:{port}",
        'de': 'seine Konsole auf 127.0.0.1:{port} dieses Rechners'},
    "its console on {host}'s 127.0.0.1:{port}": {
        'en': "its console on {host}'s 127.0.0.1:{port}",
        'de': 'seine Konsole auf 127.0.0.1:{port} von {host}'},
    'ARTEX console…': {
        'en': 'ARTEX console…',
        'de': 'ARTEX-Konsole…'},
    "This start runs on {host}: the console is on {host}'s 127.0.0.1. Reach it from here through an SSH tunnel: {command}, then open the address above; or: sandbox-ai hosts run {host} --artex-tunnel -- artex console {start}.": {
        'en': "This start runs on {host}: the console is on {host}'s 127.0.0.1. Reach it from here through an SSH tunnel: {command}, then open the address above; or: sandbox-ai hosts run {host} --artex-tunnel -- artex console {start}.",
        'de': 'Dieser Start läuft auf {host}: Die Konsole ist auf 127.0.0.1 von {host}. Von hier erreichen Sie sie über einen SSH-Tunnel: {command}, öffnen Sie dann die Adresse oben; oder: sandbox-ai hosts run {host} --artex-tunnel -- artex console {start}.'},
    "This start runs on {host}: ARTEX's console is on {host}'s 127.0.0.1, not this computer's. Reach it from here through an SSH tunnel: {command}; its address (the next free port, if {port} is taken), user and password: sandbox-ai artex console there (sandbox-ai hosts run {host} --artex-tunnel -- artex console NAME opens the tunnel too).": {
        'en': "This start runs on {host}: ARTEX's console is on {host}'s 127.0.0.1, not this computer's. Reach it from here through an SSH tunnel: {command}; its address (the next free port, if {port} is taken), user and password: sandbox-ai artex console there (sandbox-ai hosts run {host} --artex-tunnel -- artex console NAME opens the tunnel too).",
        'de': 'Dieser Start läuft auf {host}: Die Konsole von ARTEX ist auf 127.0.0.1 von {host}, nicht dieses Rechners. Von hier erreichen Sie sie über einen SSH-Tunnel: {command}; ihre Adresse (der nächste freie Port, falls {port} belegt ist), Benutzer und Passwort: dort sandbox-ai artex console (sandbox-ai hosts run {host} --artex-tunnel -- artex console NAME öffnet auch den Tunnel).'},
    # == Connections: the connections that were no HTTP (databases, mail, raw TCP: the capture of the proxy) ==
    'Copy as hex dump': {
        'en': 'Copy as hex dump',
        'de': 'Als Hex-Dump kopieren'},
    'protocol': {
        'en': 'protocol',
        'de': 'Protokoll'},
    'Only connections that spoke this protocol: http, tls, postgres, mysql, redis, smtp, ssh, tcp …; several with commas': {
        'en': 'Only connections that spoke this protocol: http, tls, postgres, mysql, redis, smtp, ssh, tcp …; several with commas',
        'de': 'Nur Verbindungen mit diesem Protokoll: http, tls, postgres, mysql, redis, smtp, ssh, tcp …; mehrere durch Kommas getrennt'},
    'This sandbox-ai cannot filter by {what} yet: update it.': {
        'en': 'This sandbox-ai cannot filter by {what} yet: update it.',
        'de': 'Dieses sandbox-ai kann noch nicht nach {what} filtern: aktualisieren Sie es.'},
    'The bytes of this connection are not read (yet).': {
        'en': 'The bytes of this connection are not read (yet).',
        'de': 'Die Bytes dieser Verbindung sind (noch) nicht gelesen.'},
    'This connection was no HTTP.': {
        'en': 'This connection was no HTTP.',
        'de': 'Diese Verbindung war kein HTTP.'},
    'the proxy held too much at once': {
        'en': 'the proxy held too much at once',
        'de': 'der Proxy hielt zu viel auf einmal'},
    'too many turns': {
        'en': 'too many turns',
        'de': 'zu viele Wechsel'},
    'at {limit} KiB: the setting tcp_capture_limit': {
        'en': 'at {limit} KiB: the setting tcp_capture_limit',
        'de': 'bei {limit} KiB: die Einstellung tcp_capture_limit'},
    "The client's bytes are cut ({why}).": {
        'en': "The client's bytes are cut ({why}).",
        'de': 'Die Bytes des Clients sind abgeschnitten ({why}).'},
    "The server's bytes are cut ({why}).": {
        'en': "The server's bytes are cut ({why}).",
        'de': 'Die Bytes des Servers sind abgeschnitten ({why}).'},
    '{count} credential(s) sandbox-ai put in are stars of the same length.': {
        'en': '{count} credential(s) sandbox-ai put in are stars of the same length.',
        'de': '{count} von sandbox-ai eingesetzte Zugangsdaten sind Sterne gleicher Länge.'},
    'redact_activity masked something: not byte for byte.': {
        'en': 'redact_activity masked something: not byte for byte.',
        'de': 'redact_activity hat etwas maskiert: nicht Byte für Byte.'},
    '{protocol}: told by the port alone.': {
        'en': '{protocol}: told by the port alone.',
        'de': '{protocol}: nur am Port erkannt.'},
    'Not kept: {why}': {
        'en': 'Not kept: {why}',
        'de': 'Nicht aufbewahrt: {why}'},
    'Not readable: {why}': {
        'en': 'Not readable: {why}',
        'de': 'Nicht lesbar: {why}'},
}
