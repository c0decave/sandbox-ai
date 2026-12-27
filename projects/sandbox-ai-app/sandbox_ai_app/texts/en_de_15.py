"""English and German texts of the app, part 15 (i18n.TEXTS: every entry has both). The Connections page's flows of
the UDP relay (--allow-udp: datagram_view.py).

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    'Stop the start with process {pid}? It has not registered with sandbox-ai (yet), so its launcher is ended as in its terminal: its agent ends; what it did not save is lost.': {
        'en': 'Stop the start with process {pid}? It has not registered with sandbox-ai (yet), so its launcher is ended as in its terminal: its agent ends; what it did not save is lost.',
        'de': 'Den Start mit Prozess {pid} stoppen? Er hat sich (noch) nicht bei sandbox-ai registriert, daher wird sein Launcher wie in seinem Terminal beendet: Sein Agent endet; was er nicht gespeichert hat, geht verloren.'},
    'Not stopped: {error}': {
        'en': 'Not stopped: {error}',
        'de': 'Nicht gestoppt: {error}'},
    'The sandbox-ai folder of the Settings holds no sandbox-ai: {path}': {
        'en': 'The sandbox-ai folder of the Settings holds no sandbox-ai: {path}',
        'de': 'Der sandbox-ai-Ordner der Einstellungen enthält kein sandbox-ai: {path}'},
    'SANDBOX_AI_HOME holds no sandbox-ai: {path}': {
        'en': 'SANDBOX_AI_HOME holds no sandbox-ai: {path}',
        'de': 'SANDBOX_AI_HOME enthält kein sandbox-ai: {path}'},
    'sandbox-ai is not installed.': {
        'en': 'sandbox-ai is not installed.',
        'de': 'sandbox-ai ist nicht installiert.'},
    'Use the installed sandbox-ai': {
        'en': 'Use the installed sandbox-ai',
        'de': 'Das installierte sandbox-ai verwenden'},
    'Use {path}': {
        'en': 'Use {path}',
        'de': '{path} verwenden'},
    'Install sandbox-ai': {
        'en': 'Install sandbox-ai',
        'de': 'sandbox-ai installieren'},
    'Install gets the newest signed release ({url}).': {
        'en': 'Install gets the newest signed release ({url}).',
        'de': 'Installieren holt das neueste signierte Release ({url}).'},
    '{path} holds no sandbox-ai.': {
        'en': '{path} holds no sandbox-ai.',
        'de': '{path} enthält kein sandbox-ai.'},
    'Not installed: {error}': {
        'en': 'Not installed: {error}',
        'de': 'Nicht installiert: {error}'},
    'The folder of sandbox-ai': {
        'en': 'The folder of sandbox-ai',
        'de': 'Der Ordner von sandbox-ai'},
    'Installing sandbox-ai…': {
        'en': 'Installing sandbox-ai…',
        'de': 'sandbox-ai wird installiert…'},
    "The installer's output": {
        'en': "The installer's output",
        'de': 'Die Ausgabe des Installers'},
    '{host} did not let you in with a key.': {
        'en': '{host} did not let you in with a key.',
        'de': '{host} hat Sie mit keinem Schlüssel hineingelassen.'},
    'Fix the SSH login to {host}…': {
        'en': 'Fix the SSH login to {host}…',
        'de': 'SSH-Anmeldung an {host} beheben…'},
    # == Connections: the flows of the UDP relay (--allow-udp: datagram_view.notes) ==
    'The capture keeps {limit} bytes each way per flow: {cut} datagram(s) kept in part, {more} more only counted.': {
        'en': 'The capture keeps {limit} bytes each way per flow: {cut} datagram(s) kept in part, {more} more only counted.',
        'de': 'Der Mitschnitt behält {limit} Bytes je Richtung und Fluss: {cut} Datagramm(e) nur teilweise behalten, {more} weitere nur gezählt.'},
    '+{ms} ms: ICMP {error}': {
        'en': '+{ms} ms: ICMP {error}',
        'de': '+{ms} ms: ICMP {error}'},
    'The flow ended: {why}.': {
        'en': 'The flow ended: {why}.',
        'de': 'Der Fluss endete: {why}.'},
    # == Network dialog and the Allowances list: UDP targets (--allow-udp) ==
    'IP:PORT (UDP)': {
        'en': 'IP:PORT (UDP)',
        'de': 'IP:PORT (UDP)'},
    "UDP targets: each datagram goes through sandbox-ai's relay, which records it (Connections); separated by commas or spaces": {
        'en': "UDP targets: each datagram goes through sandbox-ai's relay, which records it (Connections); separated by commas or spaces",
        'de': 'UDP-Ziele: jedes Datagramm geht über das Relay von sandbox-ai, das es mitschneidet (Verbindungen); getrennt durch Kommas oder Leerzeichen'},
    'UDP port (relayed, recorded)': {
        'en': 'UDP port (relayed, recorded)',
        'de': 'UDP-Port (über das Relay, mitgeschnitten)'},
    'One line per row': {
        'en': 'One line per row',
        'de': 'Einzeilig (eingeklappt)'},
    'Every question and answer on one line, long texts cut (their whole text on hover and in Details); unchecked, on two lines': {
        'en': 'Every question and answer on one line, long texts cut (their whole text on hover and in Details); unchecked, on two lines',
        'de': 'Jede Frage und Antwort in einer Zeile, lange Texte gekürzt (der ganze Text beim Darüberfahren und unter Details); ohne Häkchen zweizeilig'},
    # == Approvals: the again note per address, a release's close, this address only (0.2.85) ==
    'allowed by a release meanwhile (not answered)': {
        'en': 'allowed by a release meanwhile (not answered)',
        'de': 'durch eine Freigabe inzwischen erlaubt (nicht beantwortet)'},
    '({name} again at this address: use Allow the name to end these questions)': {
        'en': '({name} again at this address: use Allow the name to end these questions)',
        'de': '({name} schon wieder unter dieser Adresse: Mit „Namen erlauben“ enden diese Rückfragen)'},
    '({name} again, at another address: use Allow the name to end these questions)': {
        'en': '({name} again, at another address: use Allow the name to end these questions)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Mit „Namen erlauben“ enden diese Rückfragen)'},
    '({name} again at this address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)': {
        'en': '({name} again at this address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)',
        'de': '({name} schon wieder unter dieser Adresse: Ein Name öffnet nur HTTPS (Port 443), diese Adresse muss also selbst erlaubt werden)'},
    '({name} again, at another address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)': {
        'en': '({name} again, at another address: a name opens HTTPS (port 443) only, so this address has to be allowed itself)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Ein Name öffnet nur HTTPS (Port 443), diese Adresse muss also selbst erlaubt werden)'},
    '(the {nth} question for it at this address)': {
        'en': '(the {nth} question for it at this address)',
        'de': '(die {nth} Rückfrage dazu unter dieser Adresse)'},
    '(the {nth} address for this name)': {
        'en': '(the {nth} address for this name)',
        'de': '(die {nth} Adresse zu diesem Namen)'},
    # == Approvals: what each Allow keeps, automatic answers, the name allowed, History (0.2.85, review r2) ==
    "Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow would answer it: {connection}; a looked-up name is opened, a request, a tool call or a push goes through (at most for the run). A canary's alarm, a page to open and a known malicious package stay open for you.\n\n{list}": {
        'en': "Allow the {count} open questions of {what} - {scope}?\n\nEach is answered as its own Allow would answer it: {connection}; a looked-up name is opened, a request, a tool call or a push goes through (at most for the run). A canary's alarm, a page to open and a known malicious package stay open for you.\n\n{list}",
        'de': 'Die {count} offenen Rückfragen von {what} erlauben - {scope}?\n\nJede wird so beantwortet, wie ihr eigenes Erlauben sie beantworten würde: {connection}; ein nachgeschlagener Name wird geöffnet, eine Anfrage, ein Tool-Aufruf oder ein Push geht durch (höchstens für den Lauf). Der Alarm eines Canary, eine zu öffnende Seite und ein bekannt bösartiges Paket bleiben für Sie offen.\n\n{list}'},
    'This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port 443) of every address that proves to be it).': {
        'en': 'This address only: {name} at another address is asked about again (Allow the name opens HTTPS (port 443) of every address that proves to be it).',
        'de': 'Nur diese Adresse: {name} unter einer anderen Adresse wird erneut erfragt („Namen erlauben“ öffnet HTTPS (Port 443) jeder Adresse, die sich als dieser Name erweist).'},
    'This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at each address.': {
        'en': 'This address only: a name opens HTTPS (port 443) only, so {name} at this port is asked about at each address.',
        'de': 'Nur diese Adresse: Ein Name öffnet nur HTTPS (Port 443), daher wird {name} an diesem Port an jeder Adresse erfragt.'},
    'Allow always remembers {name} for the project and releases it for this run (every address that proves to be it, HTTPS port 443) if its certificate proves it on this connection; else this address only.': {
        'en': 'Allow always remembers {name} for the project and releases it for this run (every address that proves to be it, HTTPS port 443) if its certificate proves it on this connection; else this address only.',
        'de': '„Immer erlauben“ merkt {name} für das Projekt und gibt den Namen für diesen Lauf frei (jede Adresse, die sich als dieser Name erweist, HTTPS Port 443), wenn sein Zertifikat ihn auf dieser Verbindung beweist; sonst nur diese Adresse.'},
    'Allow always remembers {name} for the project and releases it for this run: every address that proves to be it (HTTPS, port 443).': {
        'en': 'Allow always remembers {name} for the project and releases it for this run: every address that proves to be it (HTTPS, port 443).',
        'de': '„Immer erlauben“ merkt {name} für das Projekt und gibt den Namen für diesen Lauf frei: jede Adresse, die sich als dieser Name erweist (HTTPS, Port 443).'},
    'Allow always remembers {name} for the project (sandbox-ai pinned it to this address).': {
        'en': 'Allow always remembers {name} for the project (sandbox-ai pinned it to this address).',
        'de': '„Immer erlauben“ merkt {name} für das Projekt (sandbox-ai hat den Namen auf diese Adresse festgeschrieben).'},
    'Allow always remembers this address only: {name} at another address is asked about again.': {
        'en': 'Allow always remembers this address only: {name} at another address is asked about again.',
        'de': '„Immer erlauben“ merkt nur diese Adresse: {name} unter einer anderen Adresse wird erneut erfragt.'},
    'allowed automatically (--ask allow)': {
        'en': 'allowed automatically (--ask allow)',
        'de': 'automatisch erlaubt (--ask allow)'},
    'refused automatically (--ask allow)': {
        'en': 'refused automatically (--ask allow)',
        'de': 'automatisch abgelehnt (--ask allow)'},
    'allowed automatically (released at the start: {what})': {
        'en': 'allowed automatically (released at the start: {what})',
        'de': 'automatisch erlaubt (beim Start freigegeben: {what})'},
    'refused automatically (released at the start: {what})': {
        'en': 'refused automatically (released at the start: {what})',
        'de': 'automatisch abgelehnt (beim Start freigegeben: {what})'},
    'the name {name}, once': {
        'en': 'the name {name}, once',
        'de': 'der Name {name}, einmal'},
    'the name {name}, for this run': {
        'en': 'the name {name}, for this run',
        'de': 'der Name {name}, für diesen Lauf'},
    'the name {name}, always': {
        'en': 'the name {name}, always',
        'de': 'der Name {name}, immer'},
    'answered, being applied': {
        'en': 'answered, being applied',
        'de': 'beantwortet, wird angewendet'},
    'released meanwhile: its address': {
        'en': 'released meanwhile: its address',
        'de': 'inzwischen freigegeben: seine Adresse'},
    'released meanwhile: {name} ({what})': {
        'en': 'released meanwhile: {name} ({what})',
        'de': 'inzwischen freigegeben: {name} ({what})'},
    'released meanwhile: {name}': {
        'en': 'released meanwhile: {name}',
        'de': 'inzwischen freigegeben: {name}'},
    'too many questions': {
        'en': 'too many questions',
        'de': 'zu viele Rückfragen'},
    'blocked always for this project': {
        'en': 'blocked always for this project',
        'de': 'für dieses Projekt immer blockiert'},
    'unreadable answer': {
        'en': 'unreadable answer',
        'de': 'unlesbare Antwort'},
    'the answer could not be handled': {
        'en': 'the answer could not be handled',
        'de': 'die Antwort konnte nicht verarbeitet werden'},
    'allowed with its connection question': {
        'en': 'allowed with its connection question',
        'de': 'mit ihrer Verbindungsrückfrage erlaubt'},
    'an address of a name you allowed (the name follows its addresses)': {
        'en': 'an address of a name you allowed (the name follows its addresses)',
        'de': 'eine Adresse eines Namens, den Sie erlaubt haben (der Name folgt seinen Adressen)'},
    "a connection's address is opened and remembered - where it names a host on HTTPS (port 443), the name instead if its certificate proves it on that connection: remembered and released for the run, every address that proves to be it": {
        'en': "a connection's address is opened and remembered - where it names a host on HTTPS (port 443), the name instead if its certificate proves it on that connection: remembered and released for the run, every address that proves to be it",
        'de': 'die Adresse einer Verbindung wird geöffnet und gemerkt - wo sie einen Host auf HTTPS (Port 443) nennt, stattdessen der Name, wenn sein Zertifikat ihn auf dieser Verbindung beweist: gemerkt und für den Lauf freigegeben, jede Adresse, die sich als dieser Name erweist'},
    "a connection's address is opened (that address only, not the name it claims: Allow the name on its question opens HTTPS (port 443) of every address of the name)": {
        'en': "a connection's address is opened (that address only, not the name it claims: Allow the name on its question opens HTTPS (port 443) of every address of the name)",
        'de': 'die Adresse einer Verbindung wird geöffnet (nur diese Adresse, nicht der Name, den sie angibt: „Namen erlauben“ an ihrer Rückfrage öffnet HTTPS (Port 443) jeder Adresse des Namens)'},
    "{path}: this is where the sandbox sees its folder, not a folder on {machine}. Choose the project's folder there.": {
        'en': "{path}: this is where the sandbox sees its folder, not a folder on {machine}. Choose the project's folder there.",
        'de': '{path}: So sieht die Sandbox ihren Ordner, es ist kein Ordner auf {machine}. Wählen Sie dort den Ordner des Projekts.'},
    "{path}: this is where the sandbox sees its folder, not a folder on this computer. Choose the project's folder here.": {
        'en': "{path}: this is where the sandbox sees its folder, not a folder on this computer. Choose the project's folder here.",
        'de': '{path}: So sieht die Sandbox ihren Ordner, es ist kein Ordner auf diesem Rechner. Wählen Sie hier den Ordner des Projekts.'},
    'Update sandbox-ai on {host}': {
        'en': 'Update sandbox-ai on {host}',
        'de': 'sandbox-ai auf {host} aktualisieren'},
    'Updating sandbox-ai on {host}…': {
        'en': 'Updating sandbox-ai on {host}…',
        'de': 'sandbox-ai auf {host} wird aktualisiert…'},
    'Not updated': {
        'en': 'Not updated',
        'de': 'Nicht aktualisiert'},
    'Use this folder': {
        'en': 'Use this folder',
        'de': 'Diesen Ordner verwenden'},
    'Choose another': {
        'en': 'Choose another',
        'de': 'Anderen wählen'},
    'not tried': {
        'en': 'not tried',
        'de': 'nicht versucht'},
    'Not started by itself.': {
        'en': 'Not started by itself.',
        'de': 'Nicht von selbst gestartet.'},
    'an earlier step failed: nothing starts by itself; the Board says what failed': {
        'en': 'an earlier step failed: nothing starts by itself; the Board says what failed',
        'de': 'ein früherer Schritt ist fehlgeschlagen: nichts startet von selbst; das Board sagt, was fehlschlug'},
    'Do it now': {
        'en': 'Do it now',
        'de': 'Jetzt erledigen'},
    'The team image was not built: {name} was not restarted and runs on as it was.': {
        'en': 'The team image was not built: {name} was not restarted and runs on as it was.',
        'de': 'Das Team-Image wurde nicht gebaut: {name} wurde nicht neu gestartet und läuft weiter wie bisher.'},
    'Team image': {
        'en': 'Team image',
        'de': 'Team-Image'},
    'The team image {image} is missing on {host}: build it once (some minutes), then restart?': {
        'en': 'The team image {image} is missing on {host}: build it once (some minutes), then restart?',
        'de': 'Das Team-Image {image} fehlt auf {host}: einmal bauen (einige Minuten), dann neu starten?'},
    'Build and restart': {
        'en': 'Build and restart',
        'de': 'Bauen und neu starten'},
    "The sandbox-ai on {host} ({there}) is newer than this machine's ({here}) and refused `sandbox-ai {command}`: {error}. Update this machine.": {
        'en': "The sandbox-ai on {host} ({there}) is newer than this machine's ({here}) and refused `sandbox-ai {command}`: {error}. Update this machine.",
        'de': 'Das sandbox-ai auf {host} ({there}) ist neuer als das dieses Rechners ({here}) und hat `sandbox-ai {command}` abgelehnt: {error}. Aktualisieren Sie diesen Rechner.'},
    'The sandbox-ai on {host} ({there}) refused `sandbox-ai {command}`: {error}': {
        'en': 'The sandbox-ai on {host} ({there}) refused `sandbox-ai {command}`: {error}',
        'de': 'Das sandbox-ai auf {host} ({there}) hat `sandbox-ai {command}` abgelehnt: {error}'},
    'the HOME on {host}: keys, shell start files, every other project': {
        'en': 'the HOME on {host}: keys, shell start files, every other project',
        'de': 'das HOME auf {host}: Schlüssel, Shell-Startdateien, jedes andere Projekt'},
    'Not copied: the clipboard did not take it.': {
        'en': 'Not copied: the clipboard did not take it.',
        'de': 'Nicht kopiert: Die Zwischenablage hat es nicht übernommen.'},
    # == class review R5-4: short facts in place of explanations kept shown ==
    'Last connections:': {
        'en': 'Last connections:',
        'de': 'Letzte Verbindungen:'},
    "On: a bug in Chromium's renderer can reach your files and your session.": {
        'en': "On: a bug in Chromium's renderer can reach your files and your session.",
        'de': 'An: ein Fehler in Chromiums Renderer kann Ihre Dateien und Ihre Sitzung erreichen.'},
    'No bridge between running sessions.': {
        'en': 'No bridge between running sessions.',
        'de': 'Keine Brücke zwischen laufenden Sitzungen.'},
    'No SSH session of a running sandbox.': {
        'en': 'No SSH session of a running sandbox.',
        'de': 'Keine SSH-Sitzung einer laufenden Sandbox.'},
    # == MCP: what a server needs by design (frida, onion-search), a status, no error ==
    'needs a device': {
        'en': 'needs a device',
        'de': 'braucht ein Gerät'},
    'needs Tor': {
        'en': 'needs Tor',
        'de': 'braucht Tor'},
    'Allowed already during this run: {what}': {
        'en': 'Allowed already during this run: {what}',
        'de': 'Während des Laufs schon erlaubt: {what}'},
    'What it may reach… lists everything.': {
        'en': 'What it may reach… lists everything.',
        'de': 'Was sie erreichen darf… zeigt alles.'},
    '{address} ({count} ports)': {
        'en': '{address} ({count} ports)',
        'de': '{address} ({count} Ports)'},
    '+{count} more': {
        'en': '+{count} more',
        'de': '+{count} weitere'},
    '{host} is older': {
        'en': '{host} is older',
        'de': '{host} ist älter'},
    'sandbox-ai {version} there does not take the answers of this restart: it ran without them.': {
        'en': 'sandbox-ai {version} there does not take the answers of this restart: it ran without them.',
        'de': 'sandbox-ai {version} dort nimmt die Antworten dieses Neustarts nicht: er lief ohne sie. Aktualisieren Sie es auf der Seite Hosts.'},
    'released again at its resume (this run only)': {
        'en': 'released again at its resume (this run only)',
        'de': 'bei seinem Fortsetzen wieder freigegeben (nur dieser Lauf)'},
    '{what}: released again at its resume, for this run only. Untick it at the next Release again (or Resume without them) and it is closed from the next start.': {
        'en': '{what}: released again at its resume, for this run only. Untick it at the next Release again (or Resume without them) and it is closed from the next start.',
        'de': '{what}: bei seinem Fortsetzen wieder freigegeben, nur für diesen Lauf. Entfernen Sie den Haken beim nächsten Wieder freigeben (oder Fortsetzen ohne sie), dann ist es ab dem nächsten Start zu.'},
    'Released again at its resume: a running sandbox cannot take it back. Untick it at the next Release again.': {
        'en': 'Released again at its resume: a running sandbox cannot take it back. Untick it at the next Release again.',
        'de': 'Bei seinem Fortsetzen wieder freigegeben: Eine laufende Sandbox kann es nicht zurücknehmen. Entfernen Sie den Haken beim nächsten Wieder freigeben.'},
    'Block always is capped by the security mode {mode}: deny it for this run.': {
        'en': 'Block always is capped by the security mode {mode}: deny it for this run.',
        'de': 'Immer sperren ist durch den Sicherheitsmodus {mode} begrenzt: Lehnen Sie es für diesen Lauf ab.'},
    "Block always is capped by the administrator's policy or the run's security mode: deny it for this run.": {
        'en': "Block always is capped by the administrator's policy or the run's security mode: deny it for this run.",
        'de': 'Immer sperren ist durch die Richtlinie des Administrators oder den Sicherheitsmodus des Laufs begrenzt: Lehnen Sie es für diesen Lauf ab.'},
    'connect to THIS COMPUTER (its own services) at {destination}': {
        'en': 'connect to THIS COMPUTER (its own services) at {destination}',
        'de': 'Verbindung zu DIESEM RECHNER (seine eigenen Dienste) unter {destination}'},
    "Forget the block of {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now keep refusing it until they end (allow it there on the Blocked tab).": {
        'en': "Forget the block of {entry} for {project}? The project's next sandboxes ask again. Sandboxes running now keep refusing it until they end (allow it there on the Blocked tab).",
        'de': 'Die Sperre von {entry} für {project} vergessen? Die nächsten Sandboxen des Projekts fragen wieder. Laufende Sandboxen lehnen es weiter ab, bis sie enden (dort auf dem Reiter Gesperrt erlauben).'},
    "Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running now keep what they already allowed, and refusing what was blocked, until they end.": {
        'en': "Forget these {count} entries? Their projects' next sandboxes ask again. Sandboxes running now keep what they already allowed, and refusing what was blocked, until they end.",
        'de': 'Diese {count} Einträge vergessen? Die nächsten Sandboxen ihrer Projekte fragen wieder. Laufende Sandboxen behalten, was sie schon erlaubt haben, und lehnen weiter ab, was gesperrt war, bis sie enden.'},
    'Changed in its workspace since the start (its agent runs or reads them when it starts):\n\n{files}\n\nLook at them first.': {
        'en': 'Changed in its workspace since the start (its agent runs or reads them when it starts):\n\n{files}\n\nLook at them first.',
        'de': 'Seit dem Start im Arbeitsbereich geändert (sein Agent führt sie beim Start aus oder liest sie):\n\n{files}\n\nSehen Sie sie zuerst an.'},
    'Accept and restart': {
        'en': 'Accept and restart',
        'de': 'Annehmen und neu starten'},
    'Allow the name at every address': {
        'en': 'Allow the name at every address',
        'de': 'Namen an jeder Adresse erlauben'},
    "{name} at any address until this sandbox stops: the agent picks the address (not checked before the connection); each connection must show the name's certificate": {
        'en': "{name} at any address until this sandbox stops: the agent picks the address (not checked before the connection); each connection must show the name's certificate",
        'de': '{name} an jeder Adresse, bis diese Sandbox endet: der Agent wählt die Adresse (vor der Verbindung nicht geprüft); jede Verbindung muss das Zertifikat des Namens zeigen'},
    'Offered where the name keeps asking at new addresses.': {
        'en': 'Offered where the name keeps asking at new addresses.',
        'de': 'Angeboten, wo der Name unter neuen Adressen immer wieder fragt.'},
    '({name} again, at an address that did not prove to be it: the name is released; use Allow the name at every address to end these questions)': {
        'en': '({name} again, at an address that did not prove to be it: the name is released; use Allow the name at every address to end these questions)',
        'de': '({name} schon wieder, unter einer Adresse, die sich nicht als dieser Name erwies: Der Name ist freigegeben; mit „Namen an jeder Adresse erlauben“ enden diese Rückfragen)'},
    '({name} again, at another address: use Allow the name at every address to end these questions)': {
        'en': '({name} again, at another address: use Allow the name at every address to end these questions)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Mit „Namen an jeder Adresse erlauben“ enden diese Rückfragen)'},
    'Every port of {address}': {
        'en': 'Every port of {address}',
        'de': 'Jeder Port von {address}'},
    'Every port of {address} for {run}': {
        'en': 'Every port of {address} for {run}',
        'de': 'Jeder Port von {address} für {run}'},
    'Allow every port of {address} for {run}? Its next ports are not asked about any more (as --allow-net {address}).': {
        'en': 'Allow every port of {address} for {run}? Its next ports are not asked about any more (as --allow-net {address}).',
        'de': 'Jeden Port von {address} für {run} erlauben? Nach seinen nächsten Ports wird nicht mehr gefragt (wie --allow-net {address}).'},
    "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-net {address}).": {
        'en': "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-net {address}).",
        'de': 'Auch für spätere Starts: in die vertraute .sandbox-ai.json des Projekts geschrieben (--allow-net {address}).'},
    'As --allow-net {address}: no port of it is asked about any more.': {
        'en': 'As --allow-net {address}: no port of it is asked about any more.',
        'de': 'Wie --allow-net {address}: nach keinem seiner Ports wird mehr gefragt.'},
    # == whose names the proxy reads first, per part (net peek; ARTEX off, 2026-12-24) ==
    'Name before the question…': {
        'en': 'Name before the question…',
        'de': 'Name vor der Frage…'},
    'It reads no name first: every connection it was not allowed is asked about by its address.': {
        'en': 'It reads no name first: every connection it was not allowed is asked about by its address.',
        'de': 'Es liest zuerst keinen Namen: Nach jeder Verbindung, die ihm nicht erlaubt ist, wird anhand ihrer Adresse gefragt.'},
    'The proxy reads the name an HTTPS or HTTP connection sends before it asks; off: it is asked about by its address, and a port scan sees what is really open (sandbox-ai net peek). Now: {parts}': {
        'en': 'The proxy reads the name an HTTPS or HTTP connection sends before it asks; off: it is asked about by its address, and a port scan sees what is really open (sandbox-ai net peek). Now: {parts}',
        'de': 'Der Proxy liest den Namen, den eine HTTPS- oder HTTP-Verbindung sendet, bevor er fragt; aus: Es wird nach ihrer Adresse gefragt, und ein Portscan sieht, was wirklich offen ist (sandbox-ai net peek). Jetzt: {parts}'},
    '{part}: turn off': {
        'en': '{part}: turn off',
        'de': '{part}: ausschalten'},
    '{part}: turn on': {
        'en': '{part}: turn on',
        'de': '{part}: einschalten'},
    'Name before the question: {run}': {
        'en': 'Name before the question: {run}',
        'de': 'Name vor der Frage: {run}'},
    'Now: {parts}. On, the proxy reads the name an HTTPS or HTTP connection sends before it asks; off, it is asked about by its address, and a port scan sees what is really open.': {
        'en': 'Now: {parts}. On, the proxy reads the name an HTTPS or HTTP connection sends before it asks; off, it is asked about by its address, and a port scan sees what is really open.',
        'de': 'Jetzt: {parts}. An: Der Proxy liest den Namen, den eine HTTPS- oder HTTP-Verbindung sendet, bevor er fragt; aus: Es wird nach ihrer Adresse gefragt, und ein Portscan sieht, was wirklich offen ist.'},
    # == the primary password's question where the secrets are locked (unlock_offer.title, question) ==
    'Unlock secrets - this computer': {
        'en': 'Unlock secrets - this computer',
        'de': 'Geheimnisse entsperren - dieser Computer'},
    'Unlock secrets - {host}': {
        'en': 'Unlock secrets - {host}',
        'de': 'Geheimnisse entsperren - {host}'},
    'Primary password of the secrets on this computer:': {
        'en': 'Primary password of the secrets on this computer:',
        'de': 'Hauptpasswort der Geheimnisse auf diesem Computer:'},
    'Primary password of the secrets on {host}:': {
        'en': 'Primary password of the secrets on {host}:',
        'de': 'Hauptpasswort der Geheimnisse auf {host}:'},
    # == Sessions: Add toolchain… - one its host's store lacks after all is added there, then attached ==
    '{names} is not in the store of {host}. Add it there from the signed catalog now (a download, its signature and SHA-256 checked), then attach it to {run}?': {
        'en': '{names} is not in the store of {host}. Add it there from the signed catalog now (a download, its signature and SHA-256 checked), then attach it to {run}?',
        'de': '{names} ist nicht im Lager von {host}. Jetzt dort aus dem signierten Katalog hinzufügen (ein Download, Signatur und SHA-256 geprüft) und dann in {run} einhängen?'},
    '{names} is not in the store of this machine. Add it from the signed catalog now (a download, its signature and SHA-256 checked), then attach it to {run}?': {
        'en': '{names} is not in the store of this machine. Add it from the signed catalog now (a download, its signature and SHA-256 checked), then attach it to {run}?',
        'de': '{names} ist nicht im Lager dieses Rechners. Jetzt aus dem signierten Katalog hinzufügen (ein Download, Signatur und SHA-256 geprüft) und dann in {run} einhängen?'},
    'Add and attach': {
        'en': 'Add and attach',
        'de': 'Hinzufügen und einhängen'},
    '{name} was not added on {host}, so it was not attached.': {
        'en': '{name} was not added on {host}, so it was not attached.',
        'de': '{name} wurde auf {host} nicht hinzugefügt und deshalb nicht eingehängt.'},
    '{name} was not added on this machine, so it was not attached.': {
        'en': '{name} was not added on this machine, so it was not attached.',
        'de': '{name} wurde auf diesem Rechner nicht hinzugefügt und deshalb nicht eingehängt.'},
    'Restart {start} now so that it has {name}? Its sandbox ends and starts again with it; its HOME and conversation are kept.': {
        'en': 'Restart {start} now so that it has {name}? Its sandbox ends and starts again with it; its HOME and conversation are kept.',
        'de': 'Jetzt {start} neu starten, damit es {name} hat? Seine Sandbox endet und startet damit neu; sein HOME und das Gespräch bleiben erhalten.'},
    'Allow, with logins and keys': {
        'en': 'Allow, with logins and keys',
        'de': 'Erlauben, mit Logins und Schlüsseln'},
    'Send logins and keys to an unverified server?': {
        'en': 'Send logins and keys to an unverified server?',
        'de': 'Logins und Schlüssel an einen ungeprüften Server senden?'},
    "The proxy adds the logins and keys it holds for {hosts} though nobody verified the server's certificate: whoever answers there gets them.": {
        'en': "The proxy adds the logins and keys it holds for {hosts} though nobody verified the server's certificate: whoever answers there gets them.",
        'de': 'Der Proxy fügt die Logins und Schlüssel hinzu, die er für {hosts} hält, obwohl niemand das Zertifikat des Servers geprüft hat: Wer dort antwortet, bekommt sie.'},
    'Send them': {
        'en': 'Send them',
        'de': 'Senden'},
    'Do it now, then go on?': {
        'en': 'Do it now, then go on?',
        'de': 'Jetzt erledigen und dann weitermachen?'},
    'Resume {start} {place} and go on?': {
        'en': 'Resume {start} {place} and go on?',
        'de': '{start} {place} fortsetzen und weitermachen?'},
    'UNSIGNED': {
        'en': 'UNSIGNED',
        'de': 'UNSIGNIERT'},
    'accepts the license: {terms}': {
        'en': 'accepts the license: {terms}',
        'de': 'akzeptiert die Lizenz: {terms}'},
    'in a terminal there: sudo asks for the password': {
        'en': 'in a terminal there: sudo asks for the password',
        'de': 'in einem Terminal dort: sudo fragt nach dem Passwort'},
    'in a terminal there': {
        'en': 'in a terminal there',
        'de': 'in einem Terminal dort'},
    '{missing}: which one?': {
        'en': '{missing}: which one?',
        'de': '{missing}: welches?'},
    'What fixes it {place}:': {
        'en': 'What fixes it {place}:',
        'de': 'Was es {place} behebt:'},
    'No terminal could be opened here.': {
        'en': 'No terminal could be opened here.',
        'de': 'Hier konnte kein Terminal geöffnet werden.'},
    'not done from here: {what}': {
        'en': 'not done from here: {what}',
        'de': 'nicht von hier aus erledigt: {what}'},
    'Fix it and go on': {
        'en': 'Fix it and go on',
        'de': 'Beheben und weitermachen'},
    '{what} accepts the license {terms} for you. Accept it?': {
        'en': '{what} accepts the license {terms} for you. Accept it?',
        'de': '{what} akzeptiert die Lizenz {terms} für Sie. Akzeptieren?'},
    'Not fixed: {what}': {
        'en': 'Not fixed: {what}',
        'de': 'Nicht behoben: {what}'},
    'Resume and go on': {
        'en': 'Resume and go on',
        'de': 'Fortsetzen und weitermachen'},
    '{start} was not resumed.': {
        'en': '{start} was not resumed.',
        'de': '{start} wurde nicht fortgesetzt.'},
    'Accept and go on': {
        'en': 'Accept and go on',
        'de': 'Akzeptieren und weitermachen'},
    'The toolchain catalog of {host} could not be verified ({reason}), so its {count} toolchains are not offered.': {
        'en': 'The toolchain catalog of {host} could not be verified ({reason}), so its {count} toolchains are not offered.',
        'de': 'Der Toolchain-Katalog von {host} konnte nicht geprüft werden ({reason}), deshalb werden seine {count} Toolchains nicht angeboten.'},
    'The toolchain catalog of this machine could not be verified ({reason}), so its {count} toolchains are not offered.': {
        'en': 'The toolchain catalog of this machine could not be verified ({reason}), so its {count} toolchains are not offered.',
        'de': 'Der Toolchain-Katalog dieses Rechners konnte nicht geprüft werden ({reason}), deshalb werden seine {count} Toolchains nicht angeboten.'},
    '{name} is not available for this machine ({arch}): the signed catalog has it for {arches} only.': {
        'en': '{name} is not available for this machine ({arch}): the signed catalog has it for {arches} only.',
        'de': '{name} gibt es für diese Maschine ({arch}) nicht: Der signierte Katalog hat es nur für {arches}.'},
    'Which server of the catalog?': {
        'en': 'Which server of the catalog?',
        'de': 'Welcher Server aus dem Katalog?'},
    'No toolchain is in the store, and the signed catalog offers none ({problem}).': {
        'en': 'No toolchain is in the store, and the signed catalog offers none ({problem}).',
        'de': 'Im Lager liegt keine Toolchain, und der signierte Katalog bietet keine an ({problem}).'},
    'The catalogs there offer no server that is not added already.': {
        'en': 'The catalogs there offer no server that is not added already.',
        'de': 'Die Kataloge dort bieten keinen Server an, der nicht schon hinzugefügt ist.'},
    '{start} reaches the MCP server {name} from its next start on, not now.': {
        'en': '{start} reaches the MCP server {name} from its next start on, not now.',
        'de': '{start} erreicht den MCP-Server {name} ab seinem nächsten Start, nicht jetzt.'},
    'Later': {
        'en': 'Later',
        'de': 'Später'},
    'Attach live now': {
        'en': 'Attach live now',
        'de': 'Jetzt live einhängen'},
    'Restart now': {
        'en': 'Restart now',
        'de': 'Jetzt neu starten'},
    'Give the SSH key': {
        'en': 'Give the SSH key',
        'de': 'SSH-Schlüssel geben'},
    'Give {start} the SSH key {name} now, while it runs (its MCP server joins the sandbox), and at its later starts?': {
        'en': 'Give {start} the SSH key {name} now, while it runs (its MCP server joins the sandbox), and at its later starts?',
        'de': '{start} den SSH-Schlüssel {name} jetzt geben, während es läuft (sein MCP-Server kommt in die Sandbox), und bei seinen späteren Starts?'},
    'Given.': {
        'en': 'Given.',
        'de': 'Gegeben.'},
    'From the catalog…': {
        'en': 'From the catalog…',
        'de': 'Aus dem Katalog…'},
    'A server of the catalogs there, added first, then attached': {
        'en': 'A server of the catalogs there, added first, then attached',
        'de': 'Ein Server aus den Katalogen dort, erst hinzugefügt, dann eingehängt'},
    # == What a start lacks, before a start elsewhere (fix_step.py) ==
    'it asks in a terminal': {
        'en': 'it asks in a terminal',
        'de': 'es fragt in einem Terminal'},
    "it changes the start's options": {
        'en': "it changes the start's options",
        'de': 'es ändert die Optionen des Starts'},
    'Still missing after it was made:': {
        'en': 'Still missing after it was made:',
        'de': 'Fehlt noch, nachdem es gemacht wurde:'},
    'Try anyway': {
        'en': 'Try anyway',
        'de': 'Trotzdem versuchen'},
    'This is missing {place} for {what}:\n\n{list}\n\nDo it now? Then it goes on.': {
        'en': 'This is missing {place} for {what}:\n\n{list}\n\nDo it now? Then it goes on.',
        'de': 'Das fehlt {place} für {what}:\n\n{list}\n\nJetzt machen? Danach geht es weiter.'},
    'This is missing {place} for {what}:': {
        'en': 'This is missing {place} for {what}:',
        'de': 'Das fehlt {place} für {what}:'},
    'Being made {place}: {names}': {
        'en': 'Being made {place}: {names}',
        'de': 'Wird gemacht {place}: {names}'},
    'Not made: the start did not go on.': {
        'en': 'Not made: the start did not go on.',
        'de': 'Nicht gemacht: Der Start ging nicht weiter.'},
    'the resume of {name}': {
        'en': 'the resume of {name}',
        'de': 'das Fortsetzen von {name}'},
    'the restart of {name}': {
        'en': 'the restart of {name}',
        'de': 'den Neustart von {name}'},
    # == Copy/Move to a host: what the target lacks (session_transfer.py) ==
    'the copy of {name} to {host}': {
        'en': 'the copy of {name} to {host}',
        'de': 'das Kopieren von {name} nach {host}'},
    'the move of {name} to {host}': {
        'en': 'the move of {name} to {host}',
        'de': 'das Verschieben von {name} nach {host}'},
    # == New from this sandbox: fix step ==
    'the new sandbox {name}': {
        'en': 'the new sandbox {name}',
        'de': 'die neue Sandbox {name}'},
    # == Secrets kept on another host: brought right there ==
    '{name}: kept on {hosts}.': {
        'en': '{name}: kept on {hosts}.',
        'de': '{name}: liegt auf {hosts}.'},
    '{name}: kept on no host this machine knows.': {
        'en': '{name}: kept on no host this machine knows.',
        'de': '{name}: liegt auf keinem Host, den dieser Rechner kennt.'},
    'Copy it from {host}': {
        'en': 'Copy it from {host}',
        'de': 'Von {host} kopieren'},
    'Enter it now…': {
        'en': 'Enter it now…',
        'de': 'Jetzt eingeben…'},
    # == Team start: fix step ==
    'the team {name}': {
        'en': 'the team {name}',
        'de': 'das Team {name}'},
    # == Service image not yours: added right there ==
    'Add {image} from a registry…': {
        'en': 'Add {image} from a registry…',
        'de': '{image} aus einer Registry hinzufügen…'},
    # == Board import: what is missing, made right there ==
    'Make what is missing…': {
        'en': 'Make what is missing…',
        'de': 'Fehlendes herstellen…'},
    'the import of {name}': {
        'en': 'the import of {name}',
        'de': 'den Import von {name}'},
    'Keep the secret {name} (its value typed now)': {
        'en': 'Keep the secret {name} (its value typed now)',
        'de': 'Secret {name} ablegen (Wert jetzt eingeben)'},
    'Add the identity {name}': {
        'en': 'Add the identity {name}',
        'de': 'Identität {name} hinzufügen'},
    'Pull the image {name} ({image})': {
        'en': 'Pull the image {name} ({image})',
        'de': 'Image {name} holen ({image})'},
    'Not made: {error}': {
        'en': 'Not made: {error}',
        'de': 'Nicht hergestellt: {error}'},
    'The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}.': {
        'en': 'The sandbox-ai on {host} is too old for this: `sandbox-ai {command}` there does not know {options}.',
        'de': 'Das sandbox-ai auf {host} ist dafür zu alt: `sandbox-ai {command}` kennt dort {options} nicht.'},
    'The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version (this machine has {version}).': {
        'en': 'The sandbox-ai on {host} does not know `sandbox-ai {command}` yet: it needs a newer version (this machine has {version}).',
        'de': 'Das sandbox-ai auf {host} kennt `sandbox-ai {command}` noch nicht: Es braucht eine neuere Version (dieser Rechner hat {version}).'},
    'No terminal to run it in: {command}': {
        'en': 'No terminal to run it in: {command}',
        'de': 'Kein Terminal, um es auszuführen: {command}'},
    'The terminal did not start.': {
        'en': 'The terminal did not start.',
        'de': 'Das Terminal ist nicht gestartet.'},
    'Only root updates this installation ({path}), and there is no sudo here: {command}': {
        'en': 'Only root updates this installation ({path}), and there is no sudo here: {command}',
        'de': 'Nur root aktualisiert diese Installation ({path}), und hier gibt es kein sudo: {command}'},
    'Run in a terminal': {
        'en': 'Run in a terminal',
        'de': 'Im Terminal ausführen'},
    'It runs in a terminal on {host}; sudo asks for your password there.': {
        'en': 'It runs in a terminal on {host}; sudo asks for your password there.',
        'de': 'Es läuft in einem Terminal auf {host}; sudo fragt dort nach Ihrem Passwort.'},
    'It runs in a terminal on this computer; sudo asks for your password there.': {
        'en': 'It runs in a terminal on this computer; sudo asks for your password there.',
        'de': 'Es läuft in einem Terminal auf diesem Rechner; sudo fragt dort nach Ihrem Passwort.'},
    'Fix: {command}': {
        'en': 'Fix: {command}',
        'de': 'Beheben: {command}'},
    'Does what fixes the selected check, on the host checked, then checks again': {
        'en': 'Does what fixes the selected check, on the host checked, then checks again',
        'de': 'Tut, was die gewählte Prüfung behebt, auf dem geprüften Host, und prüft dann erneut'},
    'Does what fixes every problem and warning that has a fix, on the host checked, then checks again': {
        'en': 'Does what fixes every problem and warning that has a fix, on the host checked, then checks again',
        'de': 'Tut, was jedes Problem und jede Warnung mit einer Behebung behebt, auf dem geprüften Host, und prüft dann erneut'},
    'Fixing on {host}…': {
        'en': 'Fixing on {host}…',
        'de': 'Wird auf {host} behoben…'},
    'Fixing on this computer…': {
        'en': 'Fixing on this computer…',
        'de': 'Wird auf diesem Rechner behoben…'},
    'Fix does it: {command}': {
        'en': 'Fix does it: {command}',
        'de': 'Beheben führt aus: {command}'},
    'Fix on {host}:': {
        'en': 'Fix on {host}:',
        'de': 'Auf {host} beheben:'},
    'Fix on this computer:': {
        'en': 'Fix on this computer:',
        'de': 'Auf diesem Rechner beheben:'},
    'The fix ended with exit status {status}: its terminal says why.': {
        'en': 'The fix ended with exit status {status}: its terminal says why.',
        'de': 'Die Behebung endete mit Exit-Status {status}: Ihr Terminal sagt, warum.'},
    'sudo asks for your password in the terminal.': {
        'en': 'sudo asks for your password in the terminal.',
        'de': 'sudo fragt im Terminal nach Ihrem Passwort.'},
    'This start runs on {host}: the app holds an SSH tunnel to its console for as long as it runs. Log in with this user and password; the password is new at every start of ARTEX.': {
        'en': 'This start runs on {host}: the app holds an SSH tunnel to its console for as long as it runs. Log in with this user and password; the password is new at every start of ARTEX.',
        'de': 'Dieser Start läuft auf {host}: Die App hält einen SSH-Tunnel zu seiner Konsole, solange sie läuft. Melden Sie sich mit diesem Benutzer und Passwort an; das Passwort ist bei jedem Start von ARTEX neu.'},
    'Open the console': {
        'en': 'Open the console',
        'de': 'Konsole öffnen'},
    "ARTEX's console of the board's running start in your browser, with its user and password": {
        'en': "ARTEX's console of the board's running start in your browser, with its user and password",
        'de': 'Die Konsole von ARTEX des laufenden Starts des Boards in Ihrem Browser, mit seinem Benutzer und Passwort'},
    "The board's start does not run: its console is there only while it runs.": {
        'en': "The board's start does not run: its console is there only while it runs.",
        'de': 'Der Start des Boards läuft nicht: Seine Konsole gibt es nur, solange er läuft.'},
    'This sandbox-ai records no safeguards yet.': {
        'en': 'This sandbox-ai records no safeguards yet.',
        'de': 'Dieses sandbox-ai zeichnet noch keine Schutzmaßnahmen auf.'},
    'Does what the record says would allow it: for the running sandbox at once, or a restart with the option it needs (asked first)': {
        'en': 'Does what the record says would allow it: for the running sandbox at once, or a restart with the option it needs (asked first)',
        'de': 'Tut, was laut Eintrag es erlauben würde: für die laufende Sandbox sofort, oder ein Neustart mit der Option, die sie braucht (vorher gefragt)'},
    'Run in a terminal…': {
        'en': 'Run in a terminal…',
        'de': 'Im Terminal ausführen…'},
    '{missing}: Run in a terminal… does it on {host}.': {
        'en': '{missing}: Run in a terminal… does it on {host}.',
        'de': '{missing}: „Im Terminal ausführen…“ erledigt es auf {host}.'},
    '{missing}: Run in a terminal… does it on this computer.': {
        'en': '{missing}: Run in a terminal… does it on this computer.',
        'de': '{missing}: „Im Terminal ausführen…“ erledigt es auf diesem Rechner.'},
    'This sandbox-ai is a git checkout ({path}): git pull runs in a terminal.': {
        'en': 'This sandbox-ai is a git checkout ({path}): git pull runs in a terminal.',
        'de': 'Dieses sandbox-ai ist ein git-Checkout ({path}): git pull läuft in einem Terminal.'},
    'This sandbox-ai runs from a package that does not replace itself: download the new one from the release page.': {
        'en': 'This sandbox-ai runs from a package that does not replace itself: download the new one from the release page.',
        'de': 'Dieses sandbox-ai läuft aus einem Paket, das sich nicht selbst ersetzt: Laden Sie das neue von der Release-Seite.'},
    'A pip installation: pip install -U sandbox-ai-app runs in a terminal.': {
        'en': 'A pip installation: pip install -U sandbox-ai-app runs in a terminal.',
        'de': 'Eine pip-Installation: pip install -U sandbox-ai-app läuft in einem Terminal.'},
    'Back to {version} as root: it runs in a terminal, where sudo asks for your password': {
        'en': 'Back to {version} as root: it runs in a terminal, where sudo asks for your password',
        'de': 'Zurück zu {version} als root: Es läuft in einem Terminal, wo sudo nach Ihrem Passwort fragt'},
    'Roll back to {version}': {
        'en': 'Roll back to {version}',
        'de': 'Zurück zu {version}'},
    'installed: {installed}': {
        'en': 'installed: {installed}',
        'de': 'installiert: {installed}'},
    'No browser opened it: {url}': {
        'en': 'No browser opened it: {url}',
        'de': 'Kein Browser hat es geöffnet: {url}'},
    'Open the release page': {
        'en': 'Open the release page',
        'de': 'Release-Seite öffnen'},
    'Saved: not built yet.': {
        'en': 'Saved: not built yet.',
        'de': 'Gespeichert: noch nicht gebaut.'},
    'Build the image with its saved extension': {
        'en': 'Build the image with its saved extension',
        'de': 'Das Image mit seiner gespeicherten Erweiterung bauen'},
    'its sandbox-ai is older than 0.2.76 and has no SSH keys': {
        'en': 'its sandbox-ai is older than 0.2.76 and has no SSH keys',
        'de': 'sein sandbox-ai ist älter als 0.2.76 und hat keine SSH-Schlüssel'},
    'Keep a new key…': {
        'en': 'Keep a new key…',
        'de': 'Neuen Schlüssel ablegen…'},
    'No key yet': {
        'en': 'No key yet',
        'de': 'Noch kein Schlüssel'},
    'A key file of this computer or a new key, kept as a secret on {host}, where the start runs': {
        'en': 'A key file of this computer or a new key, kept as a secret on {host}, where the start runs',
        'de': 'Eine Schlüsseldatei dieses Computers oder ein neuer Schlüssel, als Geheimnis auf {host} abgelegt, wo der Start läuft'},
    'A key file of this computer or a new key, kept as a secret on this computer, where the start runs': {
        'en': 'A key file of this computer or a new key, kept as a secret on this computer, where the start runs',
        'de': 'Eine Schlüsseldatei dieses Rechners oder ein neuer Schlüssel, als Geheimnis auf diesem Rechner abgelegt, wo der Start läuft'},
    '{path} is no private key (OpenSSH or PEM).': {
        'en': '{path} is no private key (OpenSSH or PEM).',
        'de': '{path} ist kein privater Schlüssel (OpenSSH oder PEM).'},
    'The key has a passphrase: nobody could type it at a start. Make a key without one.': {
        'en': 'The key has a passphrase: nobody could type it at a start. Make a key without one.',
        'de': 'Der Schlüssel hat eine Passphrase: Beim Start könnte sie niemand eingeben. Erstellen Sie einen Schlüssel ohne.'},
    'ssh-keygen is not installed on this computer: choose a key file instead.': {
        'en': 'ssh-keygen is not installed on this computer: choose a key file instead.',
        'de': 'ssh-keygen ist auf diesem Computer nicht installiert: Wählen Sie stattdessen eine Schlüsseldatei.'},
    'What it reaches: one or more of [USER@]HOST[:PORT], separated by commas.': {
        'en': 'What it reaches: one or more of [USER@]HOST[:PORT], separated by commas.',
        'de': 'Was er erreicht: ein oder mehrere [USER@]HOST[:PORT], durch Kommas getrennt.'},
    'Keep an SSH key': {
        'en': 'Keep an SSH key',
        'de': 'SSH-Schlüssel ablegen'},
    'lower case letters, digits, - and _': {
        'en': 'lower case letters, digits, - and _',
        'de': 'Kleinbuchstaben, Ziffern, - und _'},
    'Make a new key (ed25519, no passphrase)': {
        'en': 'Make a new key (ed25519, no passphrase)',
        'de': 'Neuen Schlüssel erstellen (ed25519, ohne Passphrase)'},
    'A key file of this computer': {
        'en': 'A key file of this computer',
        'de': 'Eine Schlüsseldatei dieses Computers'},
    'Keep it on {host}': {
        'en': 'Keep it on {host}',
        'de': 'Auf {host} ablegen'},
    'Keep it on this computer': {
        'en': 'Keep it on this computer',
        'de': 'Auf diesem Rechner ablegen'},
    'The private key': {
        'en': 'The private key',
        'de': 'Der private Schlüssel'},
    'The key file cannot be read: {error}': {
        'en': 'The key file cannot be read: {error}',
        'de': 'Die Schlüsseldatei kann nicht gelesen werden: {error}'},
    "A key's name: lower case letters, digits, - and _ (at most 27).": {
        'en': "A key's name: lower case letters, digits, - and _ (at most 27).",
        'de': 'Name eines Schlüssels: Kleinbuchstaben, Ziffern, - und _ (höchstens 27).'},
    'The key {name} was not kept.': {
        'en': 'The key {name} was not kept.',
        'de': 'Der Schlüssel {name} wurde nicht abgelegt.'},
    'The key {name} is kept. Put its public key into ~/.ssh/authorized_keys on {targets}:': {
        'en': 'The key {name} is kept. Put its public key into ~/.ssh/authorized_keys on {targets}:',
        'de': 'Der Schlüssel {name} ist abgelegt. Tragen Sie seinen öffentlichen Schlüssel in ~/.ssh/authorized_keys auf {targets} ein:'},
    'Choose the key file.': {
        'en': 'Choose the key file.',
        'de': 'Wählen Sie die Schlüsseldatei.'},
    'Install QtWebEngine': {
        'en': 'Install QtWebEngine',
        'de': 'QtWebEngine installieren'},
    "Installs PySide6-Addons (QtWebEngine) of this PySide6's version into the app's Python; Restart the app then uses it": {
        'en': "Installs PySide6-Addons (QtWebEngine) of this PySide6's version into the app's Python; Restart the app then uses it",
        'de': 'Installiert PySide6-Addons (QtWebEngine) in der Version dieses PySide6 in das Python der App; „App neu starten“ nutzt es dann'},
    'Installing QtWebEngine…': {
        'en': 'Installing QtWebEngine…',
        'de': 'QtWebEngine wird installiert…'},
    "QtWebEngine is installed: terminal tabs come with the app's next start.": {
        'en': "QtWebEngine is installed: terminal tabs come with the app's next start.",
        'de': 'QtWebEngine ist installiert: Terminal-Tabs kommen mit dem nächsten Start der App.'},
    'QtWebEngine was not installed: {error}': {
        'en': 'QtWebEngine was not installed: {error}',
        'de': 'QtWebEngine wurde nicht installiert: {error}'},
    'No new identity: the start of this browser is not known yet.': {
        'en': 'No new identity: the start of this browser is not known yet.',
        'de': 'Keine neue Identität: Der Start dieses Browsers ist noch nicht bekannt.'},
    'A new identity…': {
        'en': 'A new identity…',
        'de': 'Eine neue Identität…'},
    'New circuits on {host}.': {
        'en': 'New circuits on {host}.',
        'de': 'Neue Schaltkreise auf {host}.'},
    'The sandbox-ai of {host} has no model parameters yet.': {
        'en': 'The sandbox-ai of {host} has no model parameters yet.',
        'de': 'Das sandbox-ai von {host} hat noch keine Modellparameter.'},
    'sandbox-ai on this computer cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'sandbox-ai on this computer cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'sandbox-ai auf diesem Computer kann seine Geräte noch nicht auflisten: Geben Sie einen Pfad oder usb:VENDOR:PRODUCT[:SERIAL] ein.'},
    'sandbox-ai on {host} cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].': {
        'en': 'sandbox-ai on {host} cannot list its devices yet: type a path or usb:VENDOR:PRODUCT[:SERIAL].',
        'de': 'sandbox-ai auf {host} kann seine Geräte noch nicht auflisten: Geben Sie einen Pfad oder usb:VENDOR:PRODUCT[:SERIAL] ein.'},
    'This sandbox-ai has no marketplace browser yet (it came with 0.1.78).': {
        'en': 'This sandbox-ai has no marketplace browser yet (it came with 0.1.78).',
        'de': 'Dieses sandbox-ai hat noch keinen Marktplatz-Browser (er kam mit 0.1.78).'},
    'the sandbox-ai on {host} is too old to tell its policy (0.2.76)': {
        'en': 'the sandbox-ai on {host} is too old to tell its policy (0.2.76)',
        'de': 'das sandbox-ai auf {host} ist zu alt, um seine Richtlinie zu nennen (0.2.76)'},
    'The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78). Its kits on the tab Kits work as before.': {
        'en': 'The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78). Its kits on the tab Kits work as before.',
        'de': 'Das sandbox-ai auf {host} hat noch keinen Marktplatz-Browser (er kam mit 0.1.78). Seine Kits im Tab Kits funktionieren wie bisher.'},
    '{host} runs a sandbox-ai older than 0.2.76: it knows no such view, so the request is shown as recorded.': {
        'en': '{host} runs a sandbox-ai older than 0.2.76: it knows no such view, so the request is shown as recorded.',
        'de': 'Auf {host} läuft ein sandbox-ai älter als 0.2.76: Es kennt diese Ansicht nicht, daher wird die Anfrage wie aufgezeichnet gezeigt.'},
    "the sandbox-ai on {host} is too old to take the project's ruleset (0.2.53)": {
        'en': "the sandbox-ai on {host} is too old to take the project's ruleset (0.2.53)",
        'de': 'das sandbox-ai auf {host} ist zu alt, um das Regelwerk des Projekts zu übernehmen (0.2.53)'},
    "The sandbox-ai on {host} is older than 0.2.76: it does not know the URL guard's decisions (security test allowances).": {
        'en': "The sandbox-ai on {host} is older than 0.2.76: it does not know the URL guard's decisions (security test allowances).",
        'de': 'Das sandbox-ai auf {host} ist älter als 0.2.76: Es kennt die Entscheidungen des URL-Wächters nicht (Freigaben für Sicherheitstests).'},
    'The sandbox-ai of {host} has no llm loaded yet.': {
        'en': 'The sandbox-ai of {host} has no llm loaded yet.',
        'de': 'Das sandbox-ai von {host} hat noch kein llm loaded.'},
    'The secret {secret} is there already on {host}: replace it with this key?': {
        'en': 'The secret {secret} is there already on {host}: replace it with this key?',
        'de': 'Das Geheimnis {secret} gibt es auf {host} schon: durch diesen Schlüssel ersetzen?'},
    'The secret {secret} is there already on this computer: replace it with this key?': {
        'en': 'The secret {secret} is there already on this computer: replace it with this key?',
        'de': 'Das Geheimnis {secret} gibt es auf diesem Rechner schon: durch diesen Schlüssel ersetzen?'},
    'Format JSON': {
        'en': 'Format JSON',
        'de': 'JSON formatieren'},
    'Show a JSON body indented, in the request and the answer; Save body as… keeps the bytes as they came': {
        'en': 'Show a JSON body indented, in the request and the answer; Save body as… keeps the bytes as they came',
        'de': 'Einen JSON-Inhalt eingerückt zeigen, in Anfrage und Antwort; Inhalt speichern unter… behält die Bytes, wie sie kamen'},
    # == Connections: the filter bar, its chips and count, the search's scope (0.2.86: conn_page_filters.py) ==
    'Not a status: a number (404), a class (4xx) or none, several with commas. Refusals: Outcome.': {
        'en': 'Not a status: a number (404), a class (4xx) or none, several with commas. Refusals: Outcome.',
        'de': 'Kein Status: eine Zahl (404), eine Klasse (4xx) oder none, mehrere mit Kommas. Ablehnungen: Ergebnis.'},
    'Not a size range: 10k-2M, 10k-, -2M, >10k, <2M.': {
        'en': 'Not a size range: 10k-2M, 10k-, -2M, >10k, <2M.',
        'de': 'Kein Größenbereich: 10k-2M, 10k-, -2M, >10k, <2M.'},
    'Not a time range: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00.': {
        'en': 'Not a time range: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00.',
        'de': 'Kein Zeitbereich: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00.'},
    'Not a protocol: http, tls, postgres, redis, smtp, ssh, tcp …; several with commas.': {
        'en': 'Not a protocol: http, tls, postgres, redis, smtp, ssh, tcp …; several with commas.',
        'de': 'Kein Protokoll: http, tls, postgres, redis, smtp, ssh, tcp …; mehrere mit Kommas.'},
    'Not a content type: image, json, text/html …': {
        'en': 'Not a content type: image, json, text/html …',
        'de': 'Kein Inhaltstyp: image, json, text/html …'},
    'This kind is not known to this sandbox-ai: update it.': {
        'en': 'This kind is not known to this sandbox-ai: update it.',
        'de': 'Diese Art kennt dieses sandbox-ai nicht: Aktualisieren Sie es.'},
    'problems (refused, errors, failed)': {
        'en': 'problems (refused, errors, failed)',
        'de': 'Probleme (abgelehnt, Fehler, gescheitert)'},
    'any kind': {
        'en': 'any kind',
        'de': 'jede Art'},
    'HTTP requests': {
        'en': 'HTTP requests',
        'de': 'HTTP-Anfragen'},
    'connections': {
        'en': 'connections',
        'de': 'Verbindungen'},
    'TCP captures (no HTTP)': {
        'en': 'TCP captures (no HTTP)',
        'de': 'TCP-Mitschnitte (kein HTTP)'},
    'UDP flows': {
        'en': 'UDP flows',
        'de': 'UDP-Flüsse'},
    'host, URL or text': {
        'en': 'host, URL or text',
        'de': 'Host, URL oder Text'},
    'Only the rows that hold every word (in any column); -word or !word: without the rows that hold it; *.example.org: that host and every name below it; host:NAME: that host; "two words" together. Ctrl+L': {
        'en': 'Only the rows that hold every word (in any column); -word or !word: without the rows that hold it; *.example.org: that host and every name below it; host:NAME: that host; "two words" together. Ctrl+L',
        'de': 'Nur die Zeilen, die jedes Wort enthalten (in irgendeiner Spalte); -wort oder !wort: ohne die Zeilen, die es enthalten; *.example.org: dieser Host und jeder Name darunter; host:NAME: dieser Host; "zwei Wörter" zusammen. Strg+L'},
    'any': {
        'en': 'any',
        'de': 'alle'},
    'Only requests of this method; a connection that was no HTTP: its protocol (as the Method column shows it); several with commas': {
        'en': 'Only requests of this method; a connection that was no HTTP: its protocol (as the Method column shows it); several with commas',
        'de': 'Nur Anfragen mit dieser Methode; eine Verbindung, die kein HTTP war: ihr Protokoll (wie die Spalte Methode es zeigt); mehrere mit Kommas'},
    'Only answers of this status: 404, a class like 4xx, none (no answer); several with commas': {
        'en': 'Only answers of this status: 404, a class like 4xx, none (no answer); several with commas',
        'de': 'Nur Antworten mit diesem Status: 404, eine Klasse wie 4xx, none (keine Antwort); mehrere mit Kommas'},
    'Only HTTP requests, connections (TLS, TCP, their refusals), connections that were no HTTP (their bytes captured), UDP flows (QUIC too) or DNS': {
        'en': 'Only HTTP requests, connections (TLS, TCP, their refusals), connections that were no HTTP (their bytes captured), UDP flows (QUIC too) or DNS',
        'de': 'Nur HTTP-Anfragen, Verbindungen (TLS, TCP, ihre Ablehnungen), Verbindungen, die kein HTTP waren (ihre Bytes mitgeschnitten), UDP-Flüsse (auch QUIC) oder DNS'},
    'Protocol, content type, size and time': {
        'en': 'Protocol, content type, size and time',
        'de': 'Protokoll, Inhaltstyp, Größe und Zeit'},
    'http, redis …': {
        'en': 'http, redis …',
        'de': 'http, redis …'},
    'image, json …': {
        'en': 'image, json …',
        'de': 'image, json …'},
    '10k-2M': {
        'en': '10k-2M',
        'de': '10k-2M'},
    'Only requests of this many bytes in and out together: 10k-2M, 10k-, -2M, >10k, <2M': {
        'en': 'Only requests of this many bytes in and out together: 10k-2M, 10k-, -2M, >10k, <2M',
        'de': 'Nur Anfragen mit so vielen Bytes hinein und hinaus zusammen: 10k-2M, 10k-, -2M, >10k, <2M'},
    "Only requests of this time: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00 (a time of day: the first such time from the log's start on, also past midnight)": {
        'en': "Only requests of this time: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00 (a time of day: the first such time from the log's start on, also past midnight)",
        'de': 'Nur Anfragen dieser Zeit: 10:15-11:00, 10:15-, -11:00, 2026-12-19, 2026-12-19T10:00-2026-12-19T12:00 (eine Uhrzeit: die erste solche ab dem Beginn des Protokolls, auch nach Mitternacht)'},
    'The match before, in this request or the requests above (Shift+F3)': {
        'en': 'The match before, in this request or the requests above (Shift+F3)',
        'de': 'Der Treffer davor, in dieser Anfrage oder den Anfragen darüber (Umschalt+F3)'},
    'The next match, in this request or the requests below (F3)': {
        'en': 'The next match, in this request or the requests below (F3)',
        'de': 'Der nächste Treffer, in dieser Anfrage oder den Anfragen darunter (F3)'},
    'Connections shown': {
        'en': 'Connections shown',
        'de': 'Gezeigte Verbindungen'},
    'Reset filters': {
        'en': 'Reset filters',
        'de': 'Filter zurücksetzen'},
    'Show every connection again: every filter emptied, only matching off': {
        'en': 'Show every connection again: every filter emptied, only matching off',
        'de': 'Wieder jede Verbindung zeigen: jeder Filter geleert, nur Treffer aus'},
    'Protocol': {
        'en': 'Protocol',
        'de': 'Protokoll'},
    'Content type': {
        'en': 'Content type',
        'de': 'Inhaltstyp'},
    'More filters': {
        'en': 'More filters',
        'de': 'Weitere Filter'},
    'Remove the filter {filter}': {
        'en': 'Remove the filter {filter}',
        'de': 'Den Filter {filter} entfernen'},
    'All {count} shown': {
        'en': 'All {count} shown',
        'de': 'Alle {count} gezeigt'},
    'searching…': {
        'en': 'searching…',
        'de': 'suche…'},
    'Show only {host}': {
        'en': 'Show only {host}',
        'de': 'Nur {host} zeigen'},
    'Hide {host}': {
        'en': 'Hide {host}',
        'de': '{host} ausblenden'},
    '{text} (only matching)': {
        'en': '{text} (only matching)',
        'de': '{text} (nur Treffer)'},
    '{shown} of {count} shown': {
        'en': '{shown} of {count} shown',
        'de': '{shown} von {count} gezeigt'},
    'None of {count} shown – hidden by: {filters}': {
        'en': 'None of {count} shown – hidden by: {filters}',
        'de': 'Keine von {count} gezeigt – ausgeblendet durch: {filters}'},
    'none in this request': {
        'en': 'none in this request',
        'de': 'keiner in dieser Anfrage'},
    'in this request: {at} of {count}': {
        'en': 'in this request: {at} of {count}',
        'de': 'in dieser Anfrage: {at} von {count}'},
    'requests found: {count}': {
        'en': 'requests found: {count}',
        'de': 'gefundene Anfragen: {count}'},
    'Read the log again while it grows, and keep its newest request in view': {
        'en': 'Read the log again while it grows, and keep its newest request in view',
        'de': 'Das Protokoll erneut lesen, während es wächst, und seine neueste Anfrage im Blick behalten'},
}
