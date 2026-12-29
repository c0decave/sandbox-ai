"""English and German texts of the app, part 16 (i18n.TEXTS: every entry has both). Remote parity: every action
also on a host and its sandboxes.

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    'Not a user or group ID: {value}': {
        'en': 'Not a user or group ID: {value}',
        'de': 'Keine Benutzer- oder Gruppen-ID: {value}'},
    'user ID': {
        'en': 'user ID',
        'de': 'Benutzer-ID'},
    'group ID': {
        'en': 'group ID',
        'de': 'Gruppen-ID'},
    'the login there ({id})': {
        'en': 'the login there ({id})',
        'de': 'die Anmeldung dort ({id})'},
    'Or type a numeric {name} of that system.': {
        'en': 'Or type a numeric {name} of that system.',
        'de': 'Oder eine numerische {name} dieses Systems eintippen.'},
    'nested too deep': {
        'en': 'nested too deep',
        'de': 'zu tief verschachtelt'},
    'a new file on {host} (/…)': {
        'en': 'a new file on {host} (/…)',
        'de': 'eine neue Datei auf {host} (/…)'},
    'Where the archive becomes a session: on a host it is sent there over SSH ({command})': {
        'en': 'Where the archive becomes a session: on a host it is sent there over SSH ({command})',
        'de': 'Wo aus dem Archiv eine Sitzung wird: auf einen Host wird es per SSH geschickt ({command})'},
    'On {host}, its configuration gives the sandbox:\n{items}\nImport it with these options?': {
        'en': 'On {host}, its configuration gives the sandbox:\n{items}\nImport it with these options?',
        'de': 'Auf {host} gibt ihre Konfiguration der Sandbox:\n{items}\nMit diesen Optionen importieren?'},
    'Move session {name} of {host}': {
        'en': 'Move session {name} of {host}',
        'de': 'Sitzung {name} von {host} verschieben'},
    'Copy session {name} of {host}': {
        'en': 'Copy session {name} of {host}',
        'de': 'Sitzung {name} von {host} kopieren'},
    'Where it starts: this machine or another host (sandbox-ai hosts)': {
        'en': 'Where it starts: this machine or another host (sandbox-ai hosts)',
        'de': 'Wo sie startet: dieser Rechner oder ein anderer Host (sandbox-ai hosts)'},
    'It goes there with its state and continues there, checked there first; then it is stopped on {host} (its HOME stays there until it is deleted).': {
        'en': 'It goes there with its state and continues there, checked there first; then it is stopped on {host} (its HOME stays there until it is deleted).',
        'de': 'Sie geht mit ihrem Zustand dorthin und läuft dort weiter, dort zuerst geprüft; dann wird sie auf {host} gestoppt (ihr HOME bleibt dort, bis sie gelöscht wird).'},
    'The session is on {host}: choose where it goes.': {
        'en': 'The session is on {host}: choose where it goes.',
        'de': 'Die Sitzung ist auf {host}: wählen, wohin sie geht.'},
    'Take session {name} of {source} with its state to {host} as {new}, start it there, then stop it on {source}? Its HOME stays there until it is deleted.': {
        'en': 'Take session {name} of {source} with its state to {host} as {new}, start it there, then stop it on {source}? Its HOME stays there until it is deleted.',
        'de': 'Sitzung {name} von {source} mit ihrem Zustand als {new} nach {host} bringen, dort starten, dann auf {source} stoppen? Ihr HOME bleibt dort, bis sie gelöscht wird.'},
    'The prompts of this machine, or of a host (over SSH)': {
        'en': 'The prompts of this machine, or of a host (over SSH)',
        'de': 'Die Prompts dieses Rechners oder eines Hosts (über SSH)'},
    "Whose sandbox-ai defaults: this machine's, or a host's (over SSH)": {
        'en': "Whose sandbox-ai defaults: this machine's, or a host's (over SSH)",
        'de': 'Wessen sandbox-ai-Standards: die dieses Rechners oder die eines Hosts (über SSH)'},
    'Wizard on {host} (terminal)': {
        'en': 'Wizard on {host} (terminal)',
        'de': 'Assistent auf {host} (Terminal)'},
    'Go back to the sandbox-ai version this host kept before its last update, in a terminal tab (sandbox-ai update --rollback there)': {
        'en': 'Go back to the sandbox-ai version this host kept before its last update, in a terminal tab (sandbox-ai update --rollback there)',
        'de': 'Zurück zur sandbox-ai-Version, die dieser Host vor seinem letzten Update behalten hat, in einem Terminal-Tab (sandbox-ai update --rollback dort)'},
    "Roll back the host's sandbox-ai": {
        'en': "Roll back the host's sandbox-ai",
        'de': 'sandbox-ai des Hosts zurückrollen'},
    'Go back to the sandbox-ai version kept before the last update? From then on, the update modes download and auto skip the version you leave.': {
        'en': 'Go back to the sandbox-ai version kept before the last update? From then on, the update modes download and auto skip the version you leave.',
        'de': 'Zurück zur sandbox-ai-Version, die vor dem letzten Update behalten wurde? Danach überspringen die Update-Modi download und auto die Version, die Sie verlassen.'},
    '{host}: roll back': {
        'en': '{host}: roll back',
        'de': '{host}: zurückrollen'},
    'This machine: Settings › Updates › Roll back…': {
        'en': 'This machine: Settings › Updates › Roll back…',
        'de': 'Dieser Rechner: Einstellungen › Updates › Zurückrollen…'},
    'No devices found': {
        'en': 'No devices found',
        'de': 'Keine Geräte gefunden'},
    'Made on {host} by its sandbox-ai, from its logs, and saved here.': {
        'en': 'Made on {host} by its sandbox-ai, from its logs, and saved here.',
        'de': 'Auf {host} von dessen sandbox-ai aus dessen Logs erstellt und hier gespeichert.'},
    '{path} goes to {there} on {host}': {
        'en': '{path} goes to {there} on {host}',
        'de': '{path} kommt auf {host} nach {there}'},
    'Proposed places (change a field or choose with … before Copy or Move):': {
        'en': 'Proposed places (change a field or choose with … before Copy or Move):',
        'de': 'Vorgeschlagene Orte (vor Kopieren oder Verschieben ein Feld ändern oder mit … wählen):'},
    "KNOWN MALICIOUS (listed in Datadog's malicious-software-packages-dataset)": {
        'en': "KNOWN MALICIOUS (listed in Datadog's malicious-software-packages-dataset)",
        'de': 'BEKANNT BÖSARTIG (in Datadogs malicious-software-packages-dataset geführt)'},
    'NOT looked up in the known malicious packages ({why})': {
        'en': 'NOT looked up in the known malicious packages ({why})',
        'de': 'NICHT in den bekannt bösartigen Paketen nachgeschlagen ({why})'},
    'the list here is damaged': {
        'en': 'the list here is damaged',
        'de': 'die Liste hier ist beschädigt'},
    'this run has no list of them': {
        'en': 'this run has no list of them',
        'de': 'dieser Lauf hat keine Liste davon'},
    "Asked by the package guard: this version is listed as malicious in Datadog's malicious-software-packages-dataset. Deny it unless you know why you need it; an allow covers this one download only.": {
        'en': "Asked by the package guard: this version is listed as malicious in Datadog's malicious-software-packages-dataset. Deny it unless you know why you need it; an allow covers this one download only.",
        'de': 'Der Paketwächter fragt: Diese Version wird in Datadogs malicious-software-packages-dataset als bösartig geführt. Lehnen Sie ab, es sei denn, Sie wissen, wozu Sie sie brauchen; ein Erlauben gilt nur für diesen einen Download.'},
    'The parts shown were not those of the host chosen: its own are read now.': {
        'en': 'The parts shown were not those of the host chosen: its own are read now.',
        'de': 'Die gezeigten Teile waren nicht die des gewählten Hosts: seine eigenen werden jetzt gelesen.'},
    '{start} leads no team: there is no member to remove.': {
        'en': '{start} leads no team: there is no member to remove.',
        'de': '{start} leitet kein Team: Es gibt kein Mitglied zum Entfernen.'},
    'This sandbox-ai cannot send a secret to a host yet: update it.': {
        'en': 'This sandbox-ai cannot send a secret to a host yet: update it.',
        'de': 'Dieses sandbox-ai kann noch kein Geheimnis an einen Host senden: Aktualisieren Sie es.'},
    'This sandbox-ai has no {what} yet: update it.': {
        'en': 'This sandbox-ai has no {what} yet: update it.',
        'de': 'Dieses sandbox-ai hat noch kein {what}: Aktualisieren Sie es.'},
    'This sandbox-ai cannot forward a socket of another host yet: update it.': {
        'en': 'This sandbox-ai cannot forward a socket of another host yet: update it.',
        'de': 'Dieses sandbox-ai kann noch keinen Socket eines anderen Hosts weiterleiten: Aktualisieren Sie es.'},
    'Resume {start} and add it…': {
        'en': 'Resume {start} and add it…',
        'de': '{start} fortsetzen und hinzufügen…'},
    'It is resumed on its host (asked first), then the agent joins it': {
        'en': 'It is resumed on its host (asked first), then the agent joins it',
        'de': 'Es wird auf seinem Host fortgesetzt (vorher gefragt), dann tritt der Agent bei'},
    'Reading the sessions again…': {
        'en': 'Reading the sessions again…',
        'de': 'Die Sitzungen werden erneut gelesen…'},
    'The Sessions page is not there.': {
        'en': 'The Sessions page is not there.',
        'de': 'Die Seite Sitzungen ist nicht da.'},
    '{start} is not listed on the Sessions page: it does not run any more.': {
        'en': '{start} is not listed on the Sessions page: it does not run any more.',
        'de': '{start} steht nicht auf der Seite Sitzungen: Es läuft nicht mehr.'},
    "Runs what is not done for you in a terminal tab on the board's host (sudo asks there), then looks again: {what}": {
        'en': "Runs what is not done for you in a terminal tab on the board's host (sudo asks there), then looks again: {what}",
        'de': 'Führt aus, was nicht für Sie erledigt wird, in einem Terminal-Tab auf dem Host des Boards (sudo fragt dort), und sieht dann erneut nach: {what}'},
    '{name} {version} (not in the store: the start adds it, asked first)': {
        'en': '{name} {version} (not in the store: the start adds it, asked first)',
        'de': '{name} {version} (nicht im Store: Der Start fügt sie hinzu, vorher gefragt)'},
    '{name} runs: it is paused while the restore runs (its agent would write meanwhile) and resumed after it.': {
        'en': '{name} runs: it is paused while the restore runs (its agent would write meanwhile) and resumed after it.',
        'de': '{name} läuft: Es wird pausiert, solange die Wiederherstellung läuft (sein Agent würde währenddessen schreiben), und danach fortgesetzt.'},
    'No other host is known.': {
        'en': 'No other host is known.',
        'de': 'Kein anderer Host ist bekannt.'},
    'Send a secret': {
        'en': 'Send a secret',
        'de': 'Geheimnis senden'},
    'Add a host…': {
        'en': 'Add a host…',
        'de': 'Host hinzufügen…'},
    'Your name for Git commits on this computer:': {
        'en': 'Your name for Git commits on this computer:',
        'de': 'Ihr Name für Git-Commits auf diesem Rechner:'},
    'Your e-mail address for Git commits on this computer:': {
        'en': 'Your e-mail address for Git commits on this computer:',
        'de': 'Ihre E-Mail-Adresse für Git-Commits auf diesem Rechner:'},
    "{error}\n\nOpen a terminal with ssh to {host} for the key's passphrase? Once it ends, the connection is made again.": {
        'en': "{error}\n\nOpen a terminal with ssh to {host} for the key's passphrase? Once it ends, the connection is made again.",
        'de': '{error}\n\nEin Terminal mit ssh zu {host} für die Passphrase des Schlüssels öffnen? Sobald es endet, wird die Verbindung erneut aufgebaut.'},
    "No release of sandbox-ai is published for {hosts} to download.\n\nPut this machine's sandbox-ai on them, as the installation each has there? It runs there with the rights of that installation.": {
        'en': "No release of sandbox-ai is published for {hosts} to download.\n\nPut this machine's sandbox-ai on them, as the installation each has there? It runs there with the rights of that installation.",
        'de': 'Für {hosts} ist keine Version von sandbox-ai zum Herunterladen veröffentlicht.\n\nDas sandbox-ai dieses Rechners dorthin bringen, als die Installation, die jeder dort hat? Es läuft dort mit den Rechten dieser Installation.'},
    'The extension of {name} has changes that are not saved: a build uses what is saved.': {
        'en': 'The extension of {name} has changes that are not saved: a build uses what is saved.',
        'de': 'Die Erweiterung von {name} hat ungespeicherte Änderungen: Ein Build nutzt, was gespeichert ist.'},
    'Save and build': {
        'en': 'Save and build',
        'de': 'Speichern und bauen'},
    "The kits shown were {old}'s: those of {host} are read now.": {
        'en': "The kits shown were {old}'s: those of {host} are read now.",
        'de': 'Die gezeigten Kits waren die von {old}: Die von {host} werden jetzt gelesen.'},
    '{title}: another change began while it was asked about - it starts once that one has ended.': {
        'en': '{title}: another change began while it was asked about - it starts once that one has ended.',
        'de': '{title}: Während der Frage begann eine andere Änderung - es startet, sobald diese beendet ist.'},
    'No other host': {
        'en': 'No other host',
        'de': 'Kein anderer Host'},
    'Its terminal is not open yet: the task is typed in once it is.': {
        'en': 'Its terminal is not open yet: the task is typed in once it is.',
        'de': 'Sein Terminal ist noch nicht offen: Die Aufgabe wird eingegeben, sobald es offen ist.'},
    '{path} holds no sandbox-ai (agent_sandbox.py and main.py, there or in its sandbox/ folder): not saved.': {
        'en': '{path} holds no sandbox-ai (agent_sandbox.py and main.py, there or in its sandbox/ folder): not saved.',
        'de': '{path} enthält kein sandbox-ai (agent_sandbox.py und main.py, dort oder im Ordner sandbox/): nicht gespeichert.'},
    'Its open windows ({count}) are closed first.': {
        'en': 'Its open windows ({count}) are closed first.',
        'de': 'Seine offenen Fenster ({count}) werden zuerst geschlossen.'},
    "The teams shown were {old}'s: those of {host} are read now.": {
        'en': "The teams shown were {old}'s: those of {host} are read now.",
        'de': 'Die gezeigten Teams waren die von {old}: Die von {host} werden jetzt gelesen.'},
    "Use web views without Chromium's sandbox…": {
        'en': "Use web views without Chromium's sandbox…",
        'de': 'Web-Ansichten ohne Chromiums Sandbox verwenden…'},
    "Use web views without Chromium's sandbox? Terminal tabs then work when no user namespace is free. On: a bug in Chromium's renderer can reach your files and your session. It applies after the app's restart.": {
        'en': "Use web views without Chromium's sandbox? Terminal tabs then work when no user namespace is free. On: a bug in Chromium's renderer can reach your files and your session. It applies after the app's restart.",
        'de': 'Web-Ansichten ohne Chromiums Sandbox verwenden? Terminal-Tabs funktionieren dann auch, wenn kein User-Namespace frei ist. Ein: Ein Fehler in Chromiums Renderer kann Ihre Dateien und Ihre Sitzung erreichen. Es gilt nach dem Neustart der App.'},
    'Switch on': {
        'en': 'Switch on',
        'de': 'Einschalten'},
    'The options this session was created with are not known here (its host did not say them, or it was made by an older sandbox-ai)': {
        'en': 'The options this session was created with are not known here (its host did not say them, or it was made by an older sandbox-ai)',
        'de': 'Die Optionen, mit denen diese Sitzung erstellt wurde, sind hier nicht bekannt (ihr Host hat sie nicht genannt, oder sie wurde von einem älteren sandbox-ai erstellt)'},
    'Waiting for the terminal of {name}…': {
        'en': 'Waiting for the terminal of {name}…',
        'de': 'Warten auf das Terminal von {name}…'},
    'No sandbox runs this project now.': {
        'en': 'No sandbox runs this project now.',
        'de': 'Derzeit führt keine Sandbox dieses Projekt aus.'},
    'Start the project': {
        'en': 'Start the project',
        'de': 'Projekt starten'},
    'Its browser does not run: {why}.': {
        'en': 'Its browser does not run: {why}.',
        'de': 'Sein Browser läuft nicht: {why}.'},
    'Start it again': {
        'en': 'Start it again',
        'de': 'Neu starten'},
    'Stop its browser and start it again on its host, then connect': {
        'en': 'Stop its browser and start it again on its host, then connect',
        'de': 'Seinen Browser auf seinem Host stoppen und neu starten, dann verbinden'},
    'Starting its browser again… (a minute at most)': {
        'en': 'Starting its browser again… (a minute at most)',
        'de': 'Sein Browser wird neu gestartet… (höchstens eine Minute)'},
    'A click offers the fix here, then goes on.': {
        'en': 'A click offers the fix here, then goes on.',
        'de': 'Ein Klick bietet die Lösung hier an und macht dann weiter.'},
    'Free space…': {
        'en': 'Free space…',
        'de': 'Speicher freigeben…'},
    'Free space on {host}…': {
        'en': 'Free space on {host}…',
        'de': 'Speicher auf {host} freigeben…'},
    'changed MCP definitions': {
        'en': 'changed MCP definitions',
        'de': 'geänderte MCP-Definitionen'},
    'SSH sign-in': {
        'en': 'SSH sign-in',
        'de': 'SSH-Anmeldung'},
    'SSH with legacy cryptography': {
        'en': 'SSH with legacy cryptography',
        'de': 'SSH mit veralteter Kryptografie'},
    'SSH host key': {
        'en': 'SSH host key',
        'de': 'SSH-Hostschlüssel'},
    'security mode': {
        'en': 'security mode',
        'de': 'Sicherheitsmodus'},
    'MCP server {server} of the session {session} wants to connect to {destination}': {
        'en': 'MCP server {server} of the session {session} wants to connect to {destination}',
        'de': 'MCP-Server {server} der Sitzung {session} will sich mit {destination} verbinden'},
    'MCP server {server} (started on its own) wants to connect to {destination}': {
        'en': 'MCP server {server} (started on its own) wants to connect to {destination}',
        'de': 'MCP-Server {server} (einzeln gestartet) will sich mit {destination} verbinden'},
    '(at the address {address})': {
        'en': '(at the address {address})',
        'de': '(an der Adresse {address})'},
    'use the changed definitions of the MCP server {server}: {changes} (before and after in the details; Allow always pins them for the project)': {
        'en': 'use the changed definitions of the MCP server {server}: {changes} (before and after in the details; Allow always pins them for the project)',
        'de': 'die geänderten Definitionen des MCP-Servers {server} verwenden: {changes} (vorher und nachher in den Details; „Immer erlauben“ heftet sie für das Projekt an)'},
    'sign in with the SSH key {ssh_key} to {host} as {user} (host key {hostkey}; this answer covers this one signature)': {
        'en': 'sign in with the SSH key {ssh_key} to {host} as {user} (host key {hostkey}; this answer covers this one signature)',
        'de': 'mit dem SSH-Schlüssel {ssh_key} bei {host} als {user} anmelden (Hostschlüssel {hostkey}; diese Antwort gilt für diese eine Signatur)'},
    'let the SSH proxy of the key {ssh_key} talk to {host} with legacy cryptography ({problem}); this answer covers this host for the rest of the run': {
        'en': 'let the SSH proxy of the key {ssh_key} talk to {host} with legacy cryptography ({problem}); this answer covers this host for the rest of the run',
        'de': 'den SSH-Proxy des Schlüssels {ssh_key} mit veralteter Kryptografie mit {host} sprechen lassen ({problem}); diese Antwort gilt für diesen Host bis zum Ende des Laufs'},
    'trust the host key of {host} for the SSH proxy of the key {ssh_key}: {fingerprint} (compare it with the one you know for that host; this answer covers this run)': {
        'en': 'trust the host key of {host} for the SSH proxy of the key {ssh_key}: {fingerprint} (compare it with the one you know for that host; this answer covers this run)',
        'de': 'dem Hostschlüssel von {host} für den SSH-Proxy des Schlüssels {ssh_key} vertrauen: {fingerprint} (mit dem vergleichen, den Sie für diesen Host kennen; diese Antwort gilt für diesen Lauf)'},
    'security mode {was} → {mode}': {
        'en': 'security mode {was} → {mode}',
        'de': 'Sicherheitsmodus {was} → {mode}'},
    'Asked because an MCP server reaches what its session may reach, and this is not among it. An answer opens it for this server only, not for the agent.': {
        'en': 'Asked because an MCP server reaches what its session may reach, and this is not among it. An answer opens it for this server only, not for the agent.',
        'de': 'Gefragt, weil ein MCP-Server erreicht, was seine Sitzung erreichen darf, und dies nicht dazugehört. Eine Antwort öffnet es nur für diesen Server, nicht für den Agenten.'},
    'MCP server {server} to {destination}': {
        'en': 'MCP server {server} to {destination}',
        'de': 'MCP-Server {server} nach {destination}'},
    "allowed: an MCP server's destination": {
        'en': "allowed: an MCP server's destination",
        'de': 'erlaubt: Ziel eines MCP-Servers'},
    'queued': {
        'en': 'queued',
        'de': 'wartet'},
    'building…': {
        'en': 'building…',
        'de': 'wird gebaut…'},
    'building… ({number} of {total})': {
        'en': 'building… ({number} of {total})',
        'de': 'wird gebaut… ({number} von {total})'},
    'Delete it on {host} afterwards, its HOME too': {
        'en': 'Delete it on {host} afterwards, its HOME too',
        'de': 'Danach auf {host} löschen, auch sein HOME'},
    'Delete it here afterwards, its HOME too': {
        'en': 'Delete it here afterwards, its HOME too',
        'de': 'Danach hier löschen, auch sein HOME'},
    'Once it runs on the host (every file of its state was checked there), the session it leaves behind is deleted with its HOME - logins and caches that were not copied go with it (--delete-source). Without, it stays stopped until you delete it.': {
        'en': 'Once it runs on the host (every file of its state was checked there), the session it leaves behind is deleted with its HOME - logins and caches that were not copied go with it (--delete-source). Without, it stays stopped until you delete it.',
        'de': 'Sobald sie auf dem Host läuft (jede Datei ihres Zustands wurde dort geprüft), wird die zurückbleibende Sitzung mit ihrem HOME gelöscht - nicht kopierte Anmeldungen und Caches gehen mit verloren (--delete-source). Ohne bleibt sie gestoppt, bis Sie sie löschen.'},
    'Take session {name} of {source} with its state to {host} as {new} and start it there? Once it runs there it is deleted on {source}, its HOME too (logins and caches that were not copied go with it).': {
        'en': 'Take session {name} of {source} with its state to {host} as {new} and start it there? Once it runs there it is deleted on {source}, its HOME too (logins and caches that were not copied go with it).',
        'de': 'Sitzung {name} von {source} mit ihrem Zustand als {new} nach {host} bringen und dort starten? Sobald sie dort läuft, wird sie auf {source} gelöscht, auch ihr HOME (nicht kopierte Anmeldungen und Caches gehen mit verloren).'},
    'Take session {name} with its state to {host} as {new} and start it there? Once it runs there it is deleted here, its HOME too (logins and caches that were not copied go with it).': {
        'en': 'Take session {name} with its state to {host} as {new} and start it there? Once it runs there it is deleted here, its HOME too (logins and caches that were not copied go with it).',
        'de': 'Sitzung {name} mit ihrem Zustand als {new} nach {host} bringen und dort starten? Sobald sie dort läuft, wird sie hier gelöscht, auch ihr HOME (nicht kopierte Anmeldungen und Caches gehen mit verloren).'},
    'Replace it there': {
        'en': 'Replace it there',
        'de': 'Dort ersetzen'},
    'Replace it on {host}': {
        'en': 'Replace it on {host}',
        'de': 'Auf {host} ersetzen'},
    'Not moved: the sandbox-ai on {host} is too old for it.': {
        'en': 'Not moved: the sandbox-ai on {host} is too old for it.',
        'de': 'Nicht verschoben: sandbox-ai auf {host} ist dafür zu alt.'},
    'Not copied: the sandbox-ai on {host} is too old for it.': {
        'en': 'Not copied: the sandbox-ai on {host} is too old for it.',
        'de': 'Nicht kopiert: sandbox-ai auf {host} ist dafür zu alt.'},
    '{host} has a session {name} already: replace it, or give this one another name there.': {
        'en': '{host} has a session {name} already: replace it, or give this one another name there.',
        'de': '{host} hat schon eine Sitzung {name}: ersetzen Sie sie oder geben Sie dieser dort einen anderen Namen.'},
    'Run in a terminal on {host}…': {
        'en': 'Run in a terminal on {host}…',
        'de': 'Im Terminal auf {host} ausführen…'},
    'The kill switch cuts it. What you allow meanwhile stays cut until the cut is lifted.': {
        'en': 'The kill switch cuts it. What you allow meanwhile stays cut until the cut is lifted.',
        'de': 'Der Kill-Switch kappt es. Was währenddessen erlaubt wird, bleibt gekappt, bis die Kappung aufgehoben ist.'},
    'You blocked it always for this project.': {
        'en': 'You blocked it always for this project.',
        'de': 'Für dieses Projekt ist es immer gesperrt.'},
    'Untrusted content entered the run, and the rules for tainted runs hold. Untaint takes that back, if you trust what entered.': {
        'en': 'Untrusted content entered the run, and the rules for tainted runs hold. Untaint takes that back, if you trust what entered.',
        'de': 'Nicht vertrauenswürdiger Inhalt kam in den Lauf, und die Regeln für Läufe mit Taint gelten. „Taint aufheben“ nimmt das zurück, wenn dem Hereingekommenen vertraut wird.'},
    'A download is allowed at most for this run; its package can be allowed in every run of the project.': {
        'en': 'A download is allowed at most for this run; its package can be allowed in every run of the project.',
        'de': 'Ein Download wird höchstens für diesen Lauf erlaubt; sein Paket kann für jeden Lauf des Projekts erlaubt werden.'},
    'A request with a secret is allowed at most for this run (the same kind of value to the same host is then not asked about again); that kind of value to that host can be allowed in every run of the project.': {
        'en': 'A request with a secret is allowed at most for this run (the same kind of value to the same host is then not asked about again); that kind of value to that host can be allowed in every run of the project.',
        'de': 'Eine Anfrage mit einem Geheimnis wird höchstens für diesen Lauf erlaubt (dieselbe Art von Wert an denselben Host wird dann nicht noch einmal erfragt); diese Art von Wert an diesen Host kann für jeden Lauf des Projekts erlaubt werden.'},
    'Allow {what} in every run of the project {project}, and this one for this run?': {
        'en': 'Allow {what} in every run of the project {project}, and this one for this run?',
        'de': '{what} in jedem Lauf des Projekts {project} erlauben, und diese Anfrage für diesen Lauf?'},
    'Allow in every run': {
        'en': 'Allow in every run',
        'de': 'In jedem Lauf erlauben'},
    '--gpu cannot change while it runs: choosing it restarts the session with it (asked first)': {
        'en': '--gpu cannot change while it runs: choosing it restarts the session with it (asked first)',
        'de': '--gpu lässt sich im Lauf nicht ändern: Die Auswahl startet die Sitzung damit neu (vorher wird gefragt)'},
    "Registering the project's MCP servers on {host}…": {
        'en': "Registering the project's MCP servers on {host}…",
        'de': 'Die MCP-Server des Projekts werden auf {host} registriert…'},
    'MCP server {name}: {problem}': {
        'en': 'MCP server {name}: {problem}',
        'de': 'MCP-Server {name}: {problem}'},
    "the project's MCP servers were registered": {
        'en': "the project's MCP servers were registered",
        'de': 'die MCP-Server des Projekts registriert wurden'},
    'Usage limits…': {
        'en': 'Usage limits…',
        'de': 'Nutzungslimits…'},
    'the damaged session folder {path} (its session.json cannot be read)': {
        'en': 'the damaged session folder {path} (its session.json cannot be read)',
        'de': 'der beschädigte Sitzungsordner {path} (seine session.json ist nicht lesbar)'},
    'Not removed: {path}: {why}': {
        'en': 'Not removed: {path}: {why}',
        'de': 'Nicht entfernt: {path}: {why}'},
    'The board comes from {path}, which is not trusted. On {host} the board starts as it is shown, without any project file (--no-config): nothing of that file is read there. Look at every part of the board first: whoever could write that folder chose it. Start it on {host} as shown?': {
        'en': 'The board comes from {path}, which is not trusted. On {host} the board starts as it is shown, without any project file (--no-config): nothing of that file is read there. Look at every part of the board first: whoever could write that folder chose it. Start it on {host} as shown?',
        'de': 'Das Board stammt aus {path}, dem nicht vertraut wird. Auf {host} startet das Board so, wie es angezeigt wird, ohne Projektdatei (--no-config): Von dieser Datei wird dort nichts gelesen. Sehen Sie sich zuerst jedes Teil des Boards an: Wer diesen Ordner schreiben konnte, hat ihn gewählt. Auf {host} so starten, wie angezeigt?'},
    'No project is chosen yet.': {
        'en': 'No project is chosen yet.',
        'de': 'Es ist noch kein Projekt gewählt.'},
    'Could not read the MCP servers: {error}': {
        'en': 'Could not read the MCP servers: {error}',
        'de': 'Die MCP-Server konnten nicht gelesen werden: {error}'},
    'Reach {host} again…': {
        'en': 'Reach {host} again…',
        'de': '{host} wieder erreichen…'},
    '{host} answers again.': {
        'en': '{host} answers again.',
        'de': '{host} antwortet wieder.'},
    '{host} does not answer over SSH: {said}': {
        'en': '{host} does not answer over SSH: {said}',
        'de': '{host} antwortet nicht über SSH: {said}'},
    'It is reached at {address}.': {
        'en': 'It is reached at {address}.',
        'de': 'Erreicht wird er unter {address}.'},
    'Open the Hosts page': {
        'en': 'Open the Hosts page',
        'de': 'Seite Hosts öffnen'},
    '{name}: saved into {path}: {what}. To take it back: take it off the Board and press Apply there.': {
        'en': '{name}: saved into {path}: {what}. To take it back: take it off the Board and press Apply there.',
        'de': '{name}: in {path} gespeichert: {what}. Zurücknehmen: auf dem Board entfernen und dort Übernehmen drücken.'},
    'Its tasks not done yet are closed on the task board. Its session {session} and its HOME are kept, stopped: Delete… on the Sessions page deletes them.': {
        'en': 'Its tasks not done yet are closed on the task board. Its session {session} and its HOME are kept, stopped: Delete… on the Sessions page deletes them.',
        'de': 'Seine offenen Aufgaben werden auf dem Aufgaben-Board geschlossen. Seine Sitzung {session} und sein HOME bleiben, angehalten: Löschen… auf der Seite Sitzungen löscht sie.'},
    'No budget and no spend limit hold for it.': {
        'en': 'No budget and no spend limit hold for it.',
        'de': 'Für ihn gilt weder ein Budget noch ein Ausgabenlimit.'},
    'Set a limit…': {
        'en': 'Set a limit…',
        'de': 'Limit setzen…'},
    'Spend limit': {
        'en': 'Spend limit',
        'de': 'Ausgabenlimit'},
    'Spend limit set': {
        'en': 'Spend limit set',
        'de': 'Ausgabenlimit gesetzt'},
    'the runs of {project}': {
        'en': 'the runs of {project}',
        'de': 'die Läufe von {project}'},
    'every run together': {
        'en': 'every run together',
        'de': 'alle Läufe zusammen'},
    'A spend limit for {scope}: its model requests are refused once it is used up, until it is raised or the period is over.': {
        'en': 'A spend limit for {scope}: its model requests are refused once it is used up, until it is raised or the period is over.',
        'de': 'Ein Ausgabenlimit für {scope}: Ist es aufgebraucht, werden die Modellanfragen abgelehnt, bis es erhöht wird oder der Zeitraum vorbei ist.'},
    'Per day': {
        'en': 'Per day',
        'de': 'Pro Tag'},
    'Per month': {
        'en': 'Per month',
        'de': 'Pro Monat'},
    'USD:': {
        'en': 'USD:',
        'de': 'USD:'},
    'Pinned before 0.1.133, without its project: its folder is asked for first.': {
        'en': 'Pinned before 0.1.133, without its project: its folder is asked for first.',
        'de': 'Vor 0.1.133 festgehalten, ohne sein Projekt: Zuerst wird nach dessen Ordner gefragt.'},
    '{name} is read-only for you (its permissions or its owner): it was not written.': {
        'en': '{name} is read-only for you (its permissions or its owner): it was not written.',
        'de': '{name} ist für Sie schreibgeschützt (durch seine Rechte oder seinen Besitzer): Es wurde nicht geschrieben.'},
    '{name} is read-only (its permissions): it was not written.': {
        'en': '{name} is read-only (its permissions): it was not written.',
        'de': '{name} ist schreibgeschützt (durch seine Rechte): Es wurde nicht geschrieben.'},
    'Make the file writable?': {
        'en': 'Make the file writable?',
        'de': 'Datei schreibbar machen?'},
    '{error}\n\nAllow its owner to write it (permissions {old} to {new}) and save?': {
        'en': '{error}\n\nAllow its owner to write it (permissions {old} to {new}) and save?',
        'de': '{error}\n\nDem Besitzer das Schreiben erlauben (Rechte {old} zu {new}) und speichern?'},
    'Make writable and save': {
        'en': 'Make writable and save',
        'de': 'Schreibbar machen und speichern'},
    'The start of this browser is not known yet.': {
        'en': 'The start of this browser is not known yet.',
        'de': 'Der Start dieses Browsers ist noch nicht bekannt.'},
    "Send the secret {secret} of {origin} to {host}?\n\nIts value goes from {origin} over SSH, through this computer's memory only, into the secret store of {host} (sandbox-ai secrets) and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way. To take it away there later: the Secrets tab with {host} chosen, Remove….": {
        'en': "Send the secret {secret} of {origin} to {host}?\n\nIts value goes from {origin} over SSH, through this computer's memory only, into the secret store of {host} (sandbox-ai secrets) and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way. To take it away there later: the Secrets tab with {host} chosen, Remove….",
        'de': 'Das Geheimnis {secret} von {origin} an {host} senden?\n\nSein Wert geht von {origin} über SSH, nur durch den Arbeitsspeicher dieses Rechners, in den Geheimnisspeicher von {host} (sandbox-ai secrets) und bleibt dort gespeichert: Wer {host} kontrolliert, kann es nutzen. Unterwegs steht er nie in einer Befehlszeile, einem Protokoll oder einer Datei. Um es dort später zu entfernen: der Tab Geheimnisse mit {host} gewählt, Entfernen….'},
    "This machine's sandbox-ai does not know `sandbox-ai {command}` yet: it needs a newer version.": {
        'en': "This machine's sandbox-ai does not know `sandbox-ai {command}` yet: it needs a newer version.",
        'de': 'Das sandbox-ai dieses Rechners kennt `sandbox-ai {command}` noch nicht: Es braucht eine neuere Version.'},
    'The plan is being read.': {
        'en': 'The plan is being read.',
        'de': 'Der Plan wird gelesen.'},
    'The plan could not be read.': {
        'en': 'The plan could not be read.',
        'de': 'Der Plan konnte nicht gelesen werden.'},
    'An update is running.': {
        'en': 'An update is running.',
        'de': 'Eine Aktualisierung läuft.'},
    'MCP server {name}: no catalog of {host} has it, so it is not added and the start does not go on.': {
        'en': 'MCP server {name}: no catalog of {host} has it, so it is not added and the start does not go on.',
        'de': 'MCP-Server {name}: Kein Katalog von {host} enthält ihn, daher wird er nicht hinzugefügt und der Start geht nicht weiter.'},
    'Get {name} from another host…': {
        'en': 'Get {name} from another host…',
        'de': '{name} von einem anderen Host holen…'},
    'The other hosts could not be read: {error}': {
        'en': 'The other hosts could not be read: {error}',
        'de': 'Die anderen Hosts konnten nicht gelesen werden: {error}'},
    'No other host has an MCP server {name} of your own.': {
        'en': 'No other host has an MCP server {name} of your own.',
        'de': 'Kein anderer Host hat einen eigenen MCP-Server {name}.'},
    "Which host's {name} is copied?": {
        'en': "Which host's {name} is copied?",
        'de': 'Von welchem Host wird {name} kopiert?'},
    'The settings of {host} could not be read.': {
        'en': 'The settings of {host} could not be read.',
        'de': 'Die Einstellungen von {host} konnten nicht gelesen werden.'},
    'The settings of {host} could not be read: {problem}': {
        'en': 'The settings of {host} could not be read: {problem}',
        'de': 'Die Einstellungen von {host} konnten nicht gelesen werden: {problem}'},
    'paused by a canary': {
        'en': 'paused by a canary',
        'de': 'von einem Canary pausiert'},
    'A canary paused {start} {place}: something there opened a decoy or sent a token away. Look at the canary log first; resumed, the sandbox goes on with what it holds.': {
        'en': 'A canary paused {start} {place}: something there opened a decoy or sent a token away. Look at the canary log first; resumed, the sandbox goes on with what it holds.',
        'de': 'Ein Canary hat {start} {place} pausiert: Dort wurde ein Köder geöffnet oder ein Token nach außen gesendet. Zuerst das Canary-Protokoll ansehen; fortgesetzt läuft die Sandbox mit dem weiter, was sie hat.'},
    'Canary: {canary}': {
        'en': 'Canary: {canary}',
        'de': 'Canary: {canary}'},
    'A canary paused it: resume it alone (it asks about the canary first).': {
        'en': 'A canary paused it: resume it alone (it asks about the canary first).',
        'de': 'Ein Canary hat es pausiert: einzeln fortsetzen (zuerst wird nach dem Canary gefragt).'},
    'What it may reach could not be read: {error}': {
        'en': 'What it may reach could not be read: {error}',
        'de': 'Was es erreichen darf, konnte nicht gelesen werden: {error}'},
    'This sandbox-ai does not have the system monitor yet: update it.': {
        'en': 'This sandbox-ai does not have the system monitor yet: update it.',
        'de': 'Dieses sandbox-ai hat den Systemmonitor noch nicht: bitte aktualisieren.'},
    'It has no browser: a click offers to restart it with one.': {
        'en': 'It has no browser: a click offers to restart it with one.',
        'de': 'Es hat keinen Browser: Ein Klick bietet den Neustart mit einem an.'},
    'Select a channel first.': {
        'en': 'Select a channel first.',
        'de': 'Zuerst einen Kanal auswählen.'},
    'Select a folder first.': {
        'en': 'Select a folder first.',
        'de': 'Zuerst einen Ordner auswählen.'},
    'No folder is set.': {
        'en': 'No folder is set.',
        'de': 'Es ist kein Ordner festgelegt.'},
    'No newer release is known: a click checks now.': {
        'en': 'No newer release is known: a click checks now.',
        'de': 'Keine neuere Version bekannt: Ein Klick prüft jetzt.'},
    'Select a prompt first.': {
        'en': 'Select a prompt first.',
        'de': 'Zuerst einen Prompt auswählen.'},
    'This sandbox-ai cannot attach an MCP server to a start yet: update it.': {
        'en': 'This sandbox-ai cannot attach an MCP server to a start yet: update it.',
        'de': 'Dieses sandbox-ai kann einen MCP-Server noch nicht an einen Start anhängen: bitte aktualisieren.'},
    'No': {
        'en': 'No',
        'de': 'Nein'},
    '{name} was not resumed: {error}': {
        'en': '{name} was not resumed: {error}',
        'de': '{name} wurde nicht fortgesetzt: {error}'},
    'Resuming…': {
        'en': 'Resuming…',
        'de': 'Wird fortgesetzt…'},
    '{name} stays paused.': {
        'en': '{name} stays paused.',
        'de': '{name} bleibt pausiert.'},
    '{name} is paused: it stays paused, the restore runs as it is.': {
        'en': '{name} is paused: it stays paused, the restore runs as it is.',
        'de': '{name} ist pausiert: Es bleibt pausiert, die Wiederherstellung läuft so, wie es ist.'},
    '{name} could not be paused for it: {error}': {
        'en': '{name} could not be paused for it: {error}',
        'de': '{name} konnte dafür nicht pausiert werden: {error}'},
    '{name} runs again.': {
        'en': '{name} runs again.',
        'de': '{name} läuft wieder.'},
    'Change the permission bits of {path}, then try again': {
        'en': 'Change the permission bits of {path}, then try again',
        'de': 'Die Zugriffsrechte von {path} ändern, danach erneut versuchen'},
    'Give {path} to you or one of your groups, then try again': {
        'en': 'Give {path} to you or one of your groups, then try again',
        'de': '{path} dem eigenen Benutzer oder einer der eigenen Gruppen geben, danach erneut versuchen'},
    'Mode (octal, e.g. 700 or 755) for {path}:': {
        'en': 'Mode (octal, e.g. 700 or 755) for {path}:',
        'de': 'Modus (oktal, z. B. 700 oder 755) für {path}:'},
    'Take back what a sandbox wrote as another user in {path}, then try again': {
        'en': 'Take back what a sandbox wrote as another user in {path}, then try again',
        'de': 'Zurückholen, was eine Sandbox in {path} als anderer Benutzer geschrieben hat, danach erneut versuchen'},
    '{host}: its sandboxes are not available': {
        'en': '{host}: its sandboxes are not available',
        'de': '{host}: Die Sandboxen dort sind nicht verfügbar'},
    "{name} has no SSH address among sandbox-ai's hosts.": {
        'en': "{name} has no SSH address among sandbox-ai's hosts.",
        'de': '{name} hat keine SSH-Adresse unter den Hosts von sandbox-ai.'},
    "Give the image's reference first.": {
        'en': "Give the image's reference first.",
        'de': 'Zuerst die Referenz des Images angeben.'},
    'Choose the Containerfile first.': {
        'en': 'Choose the Containerfile first.',
        'de': 'Zuerst das Containerfile wählen.'},
    'Left paused by a canary: {list}': {
        'en': 'Left paused by a canary: {list}',
        'de': 'Von einem Canary pausiert gelassen: {list}'},
    'stopped; a canary had paused it': {
        'en': 'stopped; a canary had paused it',
        'de': 'gestoppt; ein Canary hatte sie pausiert'},
    'A canary had paused {start} {place} before it stopped: something there opened a decoy or sent a token away. Look at the canary log first; after a yes it starts, or is copied, with what it holds.': {
        'en': 'A canary had paused {start} {place} before it stopped: something there opened a decoy or sent a token away. Look at the canary log first; after a yes it starts, or is copied, with what it holds.',
        'de': 'Ein Canary hatte {start} {place} pausiert, bevor sie stoppte: Dort hat etwas einen Köder geöffnet oder ein Token weggeschickt. Zuerst das Canary-Protokoll ansehen; nach einem Ja startet sie, oder wird kopiert, mit dem, was sie enthält.'},
    "A canary's pause": {
        'en': "A canary's pause",
        'de': 'Pause eines Canarys'},
    'Yes, go on': {
        'en': 'Yes, go on',
        'de': 'Ja, fortfahren'},
    'Answer the canary…': {
        'en': 'Answer the canary…',
        'de': 'Canary beantworten…'},
    'Not copied: a canary had paused {name}.': {
        'en': 'Not copied: a canary had paused {name}.',
        'de': 'Nicht kopiert: Ein Canary hatte {name} pausiert.'},
    'Not moved: a canary had paused {name}.': {
        'en': 'Not moved: a canary had paused {name}.',
        'de': 'Nicht verschoben: Ein Canary hatte {name} pausiert.'},
    'Not duplicated: a canary had paused {name}.': {
        'en': 'Not duplicated: a canary had paused {name}.',
        'de': 'Nicht dupliziert: Ein Canary hatte {name} pausiert.'},
    'Not exported: a canary had paused {name}.': {
        'en': 'Not exported: a canary had paused {name}.',
        'de': 'Nicht exportiert: Ein Canary hatte {name} pausiert.'},
    'Done: it is on {host}, stopped, not started: a canary had paused it. Its Resume there asks about the canary first.': {
        'en': 'Done: it is on {host}, stopped, not started: a canary had paused it. Its Resume there asks about the canary first.',
        'de': 'Fertig: Sie liegt auf {host}, gestoppt, nicht gestartet: Ein Canary hatte sie pausiert. Ihr Fortsetzen dort fragt zuerst nach dem Canary.'},
    'Done: it is on {host}, not started (a canary had paused it).': {
        'en': 'Done: it is on {host}, not started (a canary had paused it).',
        'de': 'Fertig: Sie liegt auf {host}, nicht gestartet (ein Canary hatte sie pausiert).'},
    'Made: {name}, stopped and not started: a canary had paused the session it comes from. Its Resume asks about the canary first.': {
        'en': 'Made: {name}, stopped and not started: a canary had paused the session it comes from. Its Resume asks about the canary first.',
        'de': 'Angelegt: {name}, gestoppt und nicht gestartet: Ein Canary hatte die Sitzung pausiert, aus der sie stammt. Ihr Fortsetzen fragt zuerst nach dem Canary.'},
    'It would be kept here marked: a canary had paused the session it comes from.': {
        'en': 'It would be kept here marked: a canary had paused the session it comes from.',
        'de': 'Sie würde hier markiert behalten: Ein Canary hatte die Sitzung pausiert, aus der sie stammt.'},
    'After the resume of {start}': {
        'en': 'After the resume of {start}',
        'de': 'Nach dem Fortsetzen von {start}'},
    '{start} was resumed {place}; what was asked for then did not work.': {
        'en': '{start} was resumed {place}; what was asked for then did not work.',
        'de': '{start} wurde {place} fortgesetzt; was danach verlangt war, hat nicht funktioniert.'},
    'The sandbox is paused.': {
        'en': 'The sandbox is paused.',
        'de': 'Die Sandbox ist pausiert.'},
    'Its own update asks there: run it in a terminal on {host} now?': {
        'en': 'Its own update asks there: run it in a terminal on {host} now?',
        'de': 'Ihr eigenes Update fragt dort nach: jetzt in einem Terminal auf {host} ausführen?'},
    'Update in a terminal on {host}': {
        'en': 'Update in a terminal on {host}',
        'de': 'In einem Terminal auf {host} aktualisieren'},
    'The sandbox-ai of {host} has no schedules yet; update it.': {
        'en': 'The sandbox-ai of {host} has no schedules yet; update it.',
        'de': 'Das sandbox-ai von {host} hat noch keine Zeitpläne; aktualisieren Sie es.'},
    'The sandbox-ai of {host} has no phone notifications yet; update it.': {
        'en': 'The sandbox-ai of {host} has no phone notifications yet; update it.',
        'de': 'Das sandbox-ai von {host} hat noch keine Benachrichtigungen aufs Telefon; aktualisieren Sie es.'},
    'The sandbox-ai there does not have the system monitor yet: update it.': {
        'en': 'The sandbox-ai there does not have the system monitor yet: update it.',
        'de': 'Das sandbox-ai dort hat den Systemmonitor noch nicht: aktualisieren Sie es.'},
    'The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the host. {error}': {
        'en': 'The sandbox-ai on {host} cannot list pentest profiles (it needs 0.2.77 or later): update the host. {error}',
        'de': 'Das sandbox-ai auf {host} kann keine Pentest-Profile auflisten (es braucht 0.2.77 oder neuer): den Host aktualisieren. {error}'},
    "The sandbox-ai on {host} does not report its browser's display (an older version): update it, then try again.": {
        'en': "The sandbox-ai on {host} does not report its browser's display (an older version): update it, then try again.",
        'de': 'Das sandbox-ai auf {host} nennt die Anzeige seines Browsers nicht (eine ältere Version): Aktualisieren Sie es und versuchen Sie es dann erneut.'},
    'The sandbox-ai there does not know llm status yet: update the host.': {
        'en': 'The sandbox-ai there does not know llm status yet: update the host.',
        'de': 'Das sandbox-ai dort kennt llm status noch nicht: Aktualisieren Sie den Host.'},
    'This folder has no project configuration: a start here takes only the options you give it. A click here opens Save as project configuration…, which writes one.': {
        'en': 'This folder has no project configuration: a start here takes only the options you give it. A click here opens Save as project configuration…, which writes one.',
        'de': 'Dieser Ordner hat keine Projektkonfiguration: Ein Start hier nimmt nur die Optionen, die Sie ihm geben. Ein Klick hier öffnet Als Projektkonfiguration speichern…; das legt eine an.'},
    'The file changed since you trusted it: the launcher refuses to start here until you review and trust it again: a click here shows it for that.': {
        'en': 'The file changed since you trusted it: the launcher refuses to start here until you review and trust it again: a click here shows it for that.',
        'de': 'Die Datei hat sich geändert, seit Sie ihr vertraut haben: Der Launcher startet hier erst, wenn Sie sie erneut prüfen und ihr vertrauen: Ein Klick hier zeigt sie dafür.'},
    'Nobody has trusted this file yet: the launcher refuses to start here until you review and trust it: a click here shows it for that.': {
        'en': 'Nobody has trusted this file yet: the launcher refuses to start here until you review and trust it: a click here shows it for that.',
        'de': 'Dieser Datei hat noch niemand vertraut: Der Launcher startet hier erst, wenn Sie sie prüfen und ihr vertrauen: Ein Klick hier zeigt sie dafür.'},
    'No host yet.': {
        'en': 'No host yet.',
        'de': 'Noch kein Host.'},
    'No change of this board to take back yet.': {
        'en': 'No change of this board to take back yet.',
        'de': 'Noch keine Änderung dieses Boards zum Zurücknehmen.'},
    'Take the last change back': {
        'en': 'Take the last change back',
        'de': 'Die letzte Änderung zurücknehmen'},
    'No change taken back to make again.': {
        'en': 'No change taken back to make again.',
        'de': 'Keine zurückgenommene Änderung zum Wiederholen.'},
    'Make the change taken back again': {
        'en': 'Make the change taken back again',
        'de': 'Die zurückgenommene Änderung wieder ausführen'},
    'For “{choice}”: choose that first.': {
        'en': 'For “{choice}”: choose that first.',
        'de': 'Für „{choice}“: zuerst das wählen.'},
    'Build again: {names}': {
        'en': 'Build again: {names}',
        'de': 'Erneut bauen: {names}'},
    'No model of this server to pair: add or load one on the server.': {
        'en': 'No model of this server to pair: add or load one on the server.',
        'de': 'Kein Modell dieses Servers für ein Paar: Fügen Sie auf dem Server eines hinzu oder laden Sie eines.'},
    'Open the LLM servers page': {
        'en': 'Open the LLM servers page',
        'de': 'Seite LLM-Server öffnen'},
    '{state}, newer image': {
        'en': '{state}, newer image',
        'de': '{state}, neueres Image'},
    'A newer image of it is there: Restart with it takes it (sandbox-ai resume NAME --restart; its state is kept, the agent continues). Until then it runs on the one it started with.': {
        'en': 'A newer image of it is there: Restart with it takes it (sandbox-ai resume NAME --restart; its state is kept, the agent continues). Until then it runs on the one it started with.',
        'de': 'Ein neueres Image ist da: Damit neu starten nimmt es (sandbox-ai resume NAME --restart; der Zustand bleibt, der Agent macht weiter). Bis dahin läuft sie auf dem, mit dem sie gestartet wurde.'},
    'Restart with the newer image': {
        'en': 'Restart with the newer image',
        'de': 'Mit dem neueren Image neu starten'},
    'daily - rebuilt in the background when outdated (the default)': {
        'en': 'daily - rebuilt in the background when outdated (the default)',
        'de': 'täglich - im Hintergrund neu gebaut, wenn veraltet (Standard)'},
    'off - rebuilt only when you say': {
        'en': 'off - rebuilt only when you say',
        'de': 'aus - nur auf Ihr Wort neu gebaut'},
    'Images in use': {
        'en': 'Images in use',
        'de': 'Benutzte Images'},
    'Set the images in use': {
        'en': 'Set the images in use',
        'de': 'Benutzte Images festlegen'},
    'This sandbox-ai does not rebuild the images in use by itself yet: update it.': {
        'en': 'This sandbox-ai does not rebuild the images in use by itself yet: update it.',
        'de': 'Dieses sandbox-ai baut die benutzten Images noch nicht selbst neu: aktualisieren Sie es.'},
    '{image} could not be built in the background: {error} (the old one is kept)': {
        'en': '{image} could not be built in the background: {error} (the old one is kept)',
        'de': '{image} konnte im Hintergrund nicht gebaut werden: {error} (das alte bleibt)'},
    'Images in use: rebuilt daily when outdated': {
        'en': 'Images in use: rebuilt daily when outdated',
        'de': 'Benutzte Images: täglich neu gebaut, wenn veraltet'},
    'Images in use: rebuilt only when you say': {
        'en': 'Images in use: rebuilt only when you say',
        'de': 'Benutzte Images: nur auf Ihr Wort neu gebaut'},
    'The update timer builds the images your sessions use again when they are outdated, at most once a day each; a running session takes the new one at its next restart.': {
        'en': 'The update timer builds the images your sessions use again when they are outdated, at most once a day each; a running session takes the new one at its next restart.',
        'de': 'Der Update-Timer baut die Images, die Ihre Sitzungen benutzen, neu, wenn sie veraltet sind, höchstens einmal am Tag je Image; eine laufende Sitzung nimmt das neue bei ihrem nächsten Neustart.'},
    'The images are built only when you say (Update everything…, sandbox-ai outdated --update).': {
        'en': 'The images are built only when you say (Update everything…, sandbox-ai outdated --update).',
        'de': 'Die Images werden nur auf Ihr Wort gebaut (Alles aktualisieren…, sandbox-ai outdated --update).'},
    'Set the images in use to {value}?': {
        'en': 'Set the images in use to {value}?',
        'de': 'Benutzte Images auf {value} setzen?'},
    'its background build failed: {error}': {
        'en': 'its background build failed: {error}',
        'de': 'sein Bau im Hintergrund ist fehlgeschlagen: {error}'},
    'Whose: this machine, or a host of sandbox-ai hosts': {
        'en': 'Whose: this machine, or a host of sandbox-ai hosts',
        'de': 'Wessen: dieser Rechner oder ein Host aus sandbox-ai hosts'},
    'On {host}:': {
        'en': 'On {host}:',
        'de': 'Auf {host}:'},
    'Image {number} of {total}: {name}': {
        'en': 'Image {number} of {total}: {name}',
        'de': 'Image {number} von {total}: {name}'},
    'Failed so far: {list}': {
        'en': 'Failed so far: {list}',
        'de': 'Bisher fehlgeschlagen: {list}'},
    'Nothing to take.': {
        'en': 'Nothing to take.',
        'de': 'Nichts zu übernehmen.'},
    'What runs on {host}': {
        'en': 'What runs on {host}',
        'de': 'Was auf {host} läuft'},
    'What runs here': {
        'en': 'What runs here',
        'de': 'Was hier läuft'},
    'Update what runs there…': {
        'en': 'Update what runs there…',
        'de': 'Aktualisieren, was dort läuft…'},
    'What runs on this host and has an update - MCP servers, toolchains, images - read there, then taken with one question (sandbox-ai outdated --update there)': {
        'en': 'What runs on this host and has an update - MCP servers, toolchains, images - read there, then taken with one question (sandbox-ai outdated --update there)',
        'de': 'Was auf diesem Host läuft und ein Update hat - MCP-Server, Toolchains, Images -, dort gelesen und mit einer Frage übernommen (sandbox-ai outdated --update dort)'},
    'This sandbox-ai cannot list what runs and has an update yet: update it.': {
        'en': 'This sandbox-ai cannot list what runs and has an update yet: update it.',
        'de': 'Dieses sandbox-ai kann noch nicht auflisten, was läuft und ein Update hat: aktualisieren Sie es.'},
    'Rebuild outdated ({count})…': {
        'en': 'Rebuild outdated ({count})…',
        'de': 'Veraltete neu bauen ({count})…'},
    'Build again every image of this host that is outdated, one after the other, asked once with the list (sandbox-ai outdated --update --only image)': {
        'en': 'Build again every image of this host that is outdated, one after the other, asked once with the list (sandbox-ai outdated --update --only image)',
        'de': 'Jedes veraltete Image dieses Hosts neu bauen, eins nach dem anderen, einmal mit der Liste gefragt (sandbox-ai outdated --update --only image)'},
    'Capabilities for this service alone (the agent gets none): {list}': {
        'en': 'Capabilities for this service alone (the agent gets none): {list}',
        'de': 'Capabilities nur für diesen Service (der Agent bekommt keine): {list}'},
    'It ended (exit {code}).': {
        'en': 'It ended (exit {code}).',
        'de': 'Er endete (Exit {code}).'},
    'Logs…': {
        'en': 'Logs…',
        'de': 'Protokolle…'},
    'Restart service': {
        'en': 'Restart service',
        'de': 'Service neu starten'},
    'Captures…': {
        'en': 'Captures…',
        'de': 'Mitschnitte…'},
    'Start its container again': {
        'en': 'Start its container again',
        'de': 'Seinen Container erneut starten'},
    'A restart runs.': {
        'en': 'A restart runs.',
        'de': 'Ein Neustart läuft.'},
    'Open folder': {
        'en': 'Open folder',
        'de': 'Ordner öffnen'},
    'Its folder on the Files page': {
        'en': 'Its folder on the Files page',
        'de': 'Sein Ordner auf der Seite Dateien'},
    'Copy the file to this computer': {
        'en': 'Copy the file to this computer',
        'de': 'Die Datei auf diesen Computer kopieren'},
    'Open in Wireshark': {
        'en': 'Open in Wireshark',
        'de': 'In Wireshark öffnen'},
    'Open the file in Wireshark here': {
        'en': 'Open the file in Wireshark here',
        'de': 'Die Datei hier in Wireshark öffnen'},
    'List its files anew': {
        'en': 'List its files anew',
        'de': 'Seine Dateien neu auflisten'},
    'Copying {name}…': {
        'en': 'Copying {name}…',
        'de': '{name} wird kopiert…'},
    'Opened in Wireshark: {path}': {
        'en': 'Opened in Wireshark: {path}',
        'de': 'In Wireshark geöffnet: {path}'},
    'This service keeps no files (files=).': {
        'en': 'This service keeps no files (files=).',
        'de': 'Dieser Service behält keine Dateien (files=).'},
    'Could not restart the service {name}: {error}': {
        'en': 'Could not restart the service {name}: {error}',
        'de': 'Der Service {name} konnte nicht neu gestartet werden: {error}'},
    'It runs (ready).': {
        'en': 'It runs (ready).',
        'de': 'Er läuft (bereit).'},
    'It starts.': {
        'en': 'It starts.',
        'de': 'Er startet.'},
    'It restarts.': {
        'en': 'It restarts.',
        'de': 'Er startet neu.'},
    'Its container is gone: what it wrote is kept.': {
        'en': 'Its container is gone: what it wrote is kept.',
        'de': 'Sein Container ist weg: was er schrieb, ist erhalten.'},
    'Logs: {name} ({start})': {
        'en': 'Logs: {name} ({start})',
        'de': 'Protokolle: {name} ({start})'},
    'Could not read the logs of {name}: {error}': {
        'en': 'Could not read the logs of {name}: {error}',
        'de': 'Die Protokolle von {name} konnten nicht gelesen werden: {error}'},
    'Captures: {name} ({start})': {
        'en': 'Captures: {name} ({start})',
        'de': 'Mitschnitt: {name} ({start})'},
    'Captures ({start})': {
        'en': 'Captures ({start})',
        'de': 'Mitschnitte ({start})'},
    'Wireshark is not installed on this computer.': {
        'en': 'Wireshark is not installed on this computer.',
        'de': 'Wireshark ist auf diesem Computer nicht installiert.'},
    'Its services wrote no files yet.': {
        'en': 'Its services wrote no files yet.',
        'de': 'Seine Services schrieben noch keine Dateien.'},
    'The service {name} was restarted': {
        'en': 'The service {name} was restarted',
        'de': 'Der Service {name} wurde neu gestartet'},
    'Wireshark did not start: {error}': {
        'en': 'Wireshark did not start: {error}',
        'de': 'Wireshark startete nicht: {error}'},
    'restarting': {
        'en': 'restarting',
        'de': 'startet neu'},
    'its container is gone': {
        'en': 'its container is gone',
        'de': 'sein Container ist weg'},
    'capabilities {list}': {
        'en': 'capabilities {list}',
        'de': 'Capabilities {list}'},
    'ended (exit {code})': {
        'en': 'ended (exit {code})',
        'de': 'beendet (Exit {code})'},
    'none; e.g. NET_RAW': {
        'en': 'none; e.g. NET_RAW',
        'de': 'keine; z. B. NET_RAW'},
    'Capabilities for the service alone, never for the agent: NAME+NAME (sandbox-ai checks the names)': {
        'en': 'Capabilities for the service alone, never for the agent: NAME+NAME (sandbox-ai checks the names)',
        'de': 'Capabilities nur für den Service, nie für den Agenten: NAME+NAME (sandbox-ai prüft die Namen)'},
    'Capabilities': {
        'en': 'Capabilities',
        'de': 'Capabilities'},
    'none; e.g. /pcap': {
        'en': 'none; e.g. /pcap',
        'de': 'keiner; z. B. /pcap'},
    'A folder of the service whose files go to a folder of the run on its host (sandbox-ai service files)': {
        'en': 'A folder of the service whose files go to a folder of the run on its host (sandbox-ai service files)',
        'de': 'Ein Ordner des Service, dessen Dateien in einen Ordner des Laufs auf seinem Host gehen (sandbox-ai service files)'},
    'Files folder': {
        'en': 'Files folder',
        'de': 'Dateiordner'},
    'every packet; e.g. tcp port 443': {
        'en': 'every packet; e.g. tcp port 443',
        'de': 'jedes Paket; z. B. tcp port 443'},
    'What tcpdump keeps (a BPF filter)': {
        'en': 'What tcpdump keeps (a BPF filter)',
        'de': 'Was tcpdump behält (ein BPF-Filter)'},
    'Entrypoint': {
        'en': 'Entrypoint',
        'de': 'Entrypoint'},
    "the image's own": {
        'en': "the image's own",
        'de': 'der des Images'},
    "the image's own; e.g. redis-server --port 7000": {
        'en': "the image's own; e.g. redis-server --port 7000",
        'de': 'der des Images; z. B. redis-server --port 7000'},
    'Words as a shell splits them; no shell runs them (no commas)': {
        'en': 'Words as a shell splits them; no shell runs them (no commas)',
        'de': 'Wörter, wie eine Shell sie trennt; keine Shell führt sie aus (keine Kommas)'},
    'An open quote: not taken': {
        'en': 'An open quote: not taken',
        'de': 'Ein offenes Anführungszeichen: nicht übernommen'},
    'Every cut could not be lifted.': {
        'en': 'Every cut could not be lifted.',
        'de': 'Nicht jede Kappung ließ sich aufheben.'},
    'Not cut on {host}.': {
        'en': 'Not cut on {host}.',
        'de': 'Auf {host} nicht gekappt.'},
    'Not lifted on {host}.': {
        'en': 'Not lifted on {host}.',
        'de': 'Auf {host} nicht aufgehoben.'},
    'Not read': {
        'en': 'Not read',
        'de': 'Nicht gelesen'},
    'The emergency stop could not be done.': {
        'en': 'The emergency stop could not be done.',
        'de': 'Der Notstopp ließ sich nicht ausführen.'},
    'Try again on {host}': {
        'en': 'Try again on {host}',
        'de': 'Auf {host} erneut versuchen'},
    'Not cut on this machine.': {
        'en': 'Not cut on this machine.',
        'de': 'Auf diesem Rechner nicht gekappt.'},
    'Not lifted on this machine.': {
        'en': 'Not lifted on this machine.',
        'de': 'Auf diesem Rechner nicht aufgehoben.'},
    'Try again on this machine': {
        'en': 'Try again on this machine',
        'de': 'Auf diesem Rechner erneut versuchen'},
    "A helper waits for its session's tasks between them: it ends with {session}": {
        'en': "A helper waits for its session's tasks between them: it ends with {session}",
        'de': 'Ein Helfer wartet zwischen den Aufgaben seiner Sitzung: Er endet mit {session}'},
    'An MCP server waits between calls: if no running sandbox uses {server} any more, stop it (that ends it for every sandbox that uses it)': {
        'en': 'An MCP server waits between calls: if no running sandbox uses {server} any more, stop it (that ends it for every sandbox that uses it)',
        'de': 'Ein MCP-Server wartet zwischen Aufrufen: Nutzt keine laufende Sandbox {server} mehr, stoppen Sie ihn (das beendet ihn für jede Sandbox, die ihn nutzt)'},
    'Choose a record first.': {
        'en': 'Choose a record first.',
        'de': 'Wählen Sie zuerst einen Eintrag.'},
    'Choose which kinds are announced (they are still listed here)': {
        'en': 'Choose which kinds are announced (they are still listed here)',
        'de': 'Wählen Sie, welche Arten gemeldet werden (sie stehen weiter hier)'},
    'Inspect {registry} again for this run…': {
        'en': 'Inspect {registry} again for this run…',
        'de': '{registry} für diesen Lauf wieder prüfen…'},
    'It stays refused.': {
        'en': 'It stays refused.',
        'de': 'Es bleibt abgelehnt.'},
    'Kinds: {kinds}.': {
        'en': 'Kinds: {kinds}.',
        'de': 'Arten: {kinds}.'},
    'Mute kinds…': {
        'en': 'Mute kinds…',
        'de': 'Arten stummschalten…'},
    'No project chosen.': {
        'en': 'No project chosen.',
        'de': 'Kein Projekt gewählt.'},
    'Nothing to do from here for this record.': {
        'en': 'Nothing to do from here for this record.',
        'de': 'Für diesen Eintrag ist von hier aus nichts zu tun.'},
    'Open a project…': {
        'en': 'Open a project…',
        'de': 'Projekt öffnen…'},
    'Open {host} to this run…': {
        'en': 'Open {host} to this run…',
        'de': '{host} für diesen Lauf öffnen…'},
    'Show its network…': {
        'en': 'Show its network…',
        'de': 'Sein Netzwerk zeigen…'},
    'Stop MCP server {server}? It ends for every sandbox that uses it.': {
        'en': 'Stop MCP server {server}? It ends for every sandbox that uses it.',
        'de': 'MCP-Server {server} stoppen? Er endet für jede Sandbox, die ihn nutzt.'},
    'Stop idle session {name}: {memory} GiB for {duration}; it is kept and can be resumed': {
        'en': 'Stop idle session {name}: {memory} GiB for {duration}; it is kept and can be resumed',
        'de': 'Untätige Sitzung {name} stoppen: {memory} GiB seit {duration}; sie bleibt erhalten und kann fortgesetzt werden'},
    'Stop the MCP server': {
        'en': 'Stop the MCP server',
        'de': 'MCP-Server stoppen'},
    'Take it back…': {
        'en': 'Take it back…',
        'de': 'Zurücknehmen…'},
    'This warning suggests no step to take from here.': {
        'en': 'This warning suggests no step to take from here.',
        'de': 'Diese Warnung schlägt keinen Schritt vor, der von hier aus geht.'},
    '{name} is taken back from the new shells of {run}.': {
        'en': '{name} is taken back from the new shells of {run}.',
        'de': '{name} ist den neuen Shells von {run} wieder entzogen.'},
    'This outcome is not known to this sandbox-ai: update it.': {
        'en': 'This outcome is not known to this sandbox-ai: update it.',
        'de': 'Dieses Ergebnis kennt dieses sandbox-ai nicht: Aktualisieren Sie es.'},
    'A use case chooses among the models of a server of yours: choose an LLM server first, or add one.': {
        'en': 'A use case chooses among the models of a server of yours: choose an LLM server first, or add one.',
        'de': 'Ein Einsatzzweck wählt unter den Modellen eines Ihrer Server: Wählen Sie zuerst einen LLM-Server oder fügen Sie einen hinzu.'},
    'A use case chooses among the models of a server of yours: choose an LLM server first.': {
        'en': 'A use case chooses among the models of a server of yours: choose an LLM server first.',
        'de': 'Ein Einsatzzweck wählt unter den Modellen eines Ihrer Server: Wählen Sie zuerst einen LLM-Server.'},
    'Add an LLM server…': {
        'en': 'Add an LLM server…',
        'de': 'LLM-Server hinzufügen…'},
    'Choose a check that has a fix: a click chooses the first.': {
        'en': 'Choose a check that has a fix: a click chooses the first.',
        'de': 'Wählen Sie eine Prüfung mit einer Behebung: Ein Klick wählt die erste.'},
    'Install for the SSH user instead': {
        'en': 'Install for the SSH user instead',
        'de': 'Stattdessen für den SSH-Benutzer installieren'},
    'No check found something to fix from here.': {
        'en': 'No check found something to fix from here.',
        'de': 'Keine Prüfung hat etwas gefunden, das sich von hier beheben lässt.'},
    'No kits yet.': {
        'en': 'No kits yet.',
        'de': 'Noch keine Kits.'},
    'No other host yet: a host added later gets the copy (and its key once it is ticked here).': {
        'en': 'No other host yet: a host added later gets the copy (and its key once it is ticked here).',
        'de': 'Noch kein anderer Host: ein später hinzugefügter Host bekommt die Kopie (und den Schlüssel, sobald er hier angehakt ist).'},
    'None yet: add one…': {
        'en': 'None yet: add one…',
        'de': 'Noch keiner: einen hinzufügen…'},
    'Not started: a canary had paused {name}.': {
        'en': 'Not started: a canary had paused {name}.',
        'de': 'Nicht gestartet: Ein Canary hatte {name} pausiert.'},
    'Not started: the VPN profile {name} is not on {host}.': {
        'en': 'Not started: the VPN profile {name} is not on {host}.',
        'de': 'Nicht gestartet: Das VPN-Profil {name} gibt es auf {host} nicht.'},
    'Nothing of the body is stored in the log (an image, video or audio answer not stored, or a download kept by its digest only).': {
        'en': 'Nothing of the body is stored in the log (an image, video or audio answer not stored, or a download kept by its digest only).',
        'de': 'Vom Inhalt ist nichts im Protokoll gespeichert (eine nicht gespeicherte Bild-, Video- oder Audio-Antwort, oder ein Download, der nur über seine Prüfsumme aufbewahrt wird).'},
    'Privacy settings…': {
        'en': 'Privacy settings…',
        'de': 'Datenschutz-Einstellungen…'},
    'Replace works in the text: a click switches to editing.': {
        'en': 'Replace works in the text: a click switches to editing.',
        'de': 'Ersetzen geht im Text: Ein Klick wechselt zum Bearbeiten.'},
    "Store images, video and audio, and the TLS proxy's debug record, are set there": {
        'en': "Store images, video and audio, and the TLS proxy's debug record, are set there",
        'de': 'Bilder, Videos und Audio speichern sowie der Debug-Eintrag des TLS-Proxys werden dort eingestellt'},
    'The Board starts on {host}, but this wizard sets up a project on this machine (its folder, LLM servers and project file).': {
        'en': 'The Board starts on {host}, but this wizard sets up a project on this machine (its folder, LLM servers and project file).',
        'de': 'Das Board startet auf {host}, aber dieser Assistent richtet ein Projekt auf diesem Rechner ein (seinen Ordner, seine LLM-Server und seine Projektdatei).'},
    "The app was closed while the board's bridges waited for their sessions, and their wait is over: {list} not made.": {
        'en': "The app was closed while the board's bridges waited for their sessions, and their wait is over: {list} not made.",
        'de': 'Die App wurde geschlossen, während die Brücken des Boards auf ihre Sitzungen warteten, und ihre Wartezeit ist vorbei: {list} nicht erstellt.'},
    "The hex editor never changes a file's size: a click switches to the text view.": {
        'en': "The hex editor never changes a file's size: a click switches to the text view.",
        'de': 'Der Hex-Editor ändert nie die Größe einer Datei: Ein Klick wechselt zur Textansicht.'},
    'This check has nothing to run from here.': {
        'en': 'This check has nothing to run from here.',
        'de': 'Für diese Prüfung gibt es von hier nichts auszuführen.'},
    'This machine is updated on the System page: a click goes there.': {
        'en': 'This machine is updated on the System page: a click goes there.',
        'de': 'Dieser Rechner wird auf der Seite System aktualisiert: Ein Klick führt dorthin.'},
    'This record has no debug record: Debug the TLS proxy was off when it was logged, or it is not a request the proxy answered.': {
        'en': 'This record has no debug record: Debug the TLS proxy was off when it was logged, or it is not a request the proxy answered.',
        'de': 'Dieser Eintrag hat keinen Debug-Eintrag: „Den TLS-Proxy debuggen“ war beim Aufzeichnen aus, oder es ist keine Anfrage, die der Proxy beantwortet hat.'},
    'This start goes through the VPN profile {name}, which is not on {host}. A Tor profile needs nothing filled in and is made now; another kind (WireGuard, OpenVPN, Mullvad, Tailscale) needs its keys or login.': {
        'en': 'This start goes through the VPN profile {name}, which is not on {host}. A Tor profile needs nothing filled in and is made now; another kind (WireGuard, OpenVPN, Mullvad, Tailscale) needs its keys or login.',
        'de': 'Dieser Start geht über das VPN-Profil {name}, das es auf {host} nicht gibt. Ein Tor-Profil braucht keine Angaben und wird jetzt angelegt; eine andere Art (WireGuard, OpenVPN, Mullvad, Tailscale) braucht ihre Schlüssel oder ihre Anmeldung.'},
    'This wizard sets up a project on this machine (its folder, LLM servers and project file).': {
        'en': 'This wizard sets up a project on this machine (its folder, LLM servers and project file).',
        'de': 'Dieser Assistent richtet ein Projekt auf diesem Rechner ein (seinen Ordner, seine LLM-Server und seine Projektdatei).'},
    'Update checks are off.': {
        'en': 'Update checks are off.',
        'de': 'Update-Prüfungen sind aus.'},
    'Update settings…': {
        'en': 'Update settings…',
        'de': 'Update-Einstellungen…'},
    'add one…': {
        'en': 'add one…',
        'de': 'einen hinzufügen…'},
    '{kind} ({type}), {size} bytes.\nSHA-256: {sha}\nNot stored: images, video and audio are kept in the connection log only with Store images, video and audio on.': {
        'en': '{kind} ({type}), {size} bytes.\nSHA-256: {sha}\nNot stored: images, video and audio are kept in the connection log only with Store images, video and audio on.',
        'de': '{kind} ({type}), {size} Bytes.\nSHA-256: {sha}\nNicht gespeichert: Bilder, Videos und Audio kommen nur mit Bilder, Videos und Audio speichern ins Verbindungsprotokoll.'},
    # == panes (pane_tree.py, files_page_06_panes.py; 0.2.89) ==
    'Drag to resize the panes; a double click makes them equal': {
        'en': 'Drag to resize the panes; a double click makes them equal',
        'de': 'Ziehen ändert die Größe der Bereiche; ein Doppelklick macht sie gleich groß'},
    'Move pane': {
        'en': 'Move pane',
        'de': 'Bereich verschieben'},
    "Drag onto another pane to move this one there (its edge: beside it; its middle: the two swap); a click shows the pane's commands": {
        'en': "Drag onto another pane to move this one there (its edge: beside it; its middle: the two swap); a click shows the pane's commands",
        'de': 'Auf einen anderen Bereich ziehen, um diesen dorthin zu verschieben (an seinen Rand: daneben; in seine Mitte: die beiden tauschen); ein Klick zeigt die Befehle des Bereichs'},
    'Only a pane of the same kind can go there': {
        'en': 'Only a pane of the same kind can go there',
        'de': 'Dorthin kann nur ein Bereich derselben Art'},
    'There is no other pane here': {
        'en': 'There is no other pane here',
        'de': 'Hier gibt es keinen anderen Bereich'},
    'Swap with': {
        'en': 'Swap with',
        'de': 'Tauschen mit'},
    "Which pane takes this pane's place?": {
        'en': "Which pane takes this pane's place?",
        'de': 'Welcher Bereich nimmt den Platz dieses Bereichs ein?'},
    'Move left': {
        'en': 'Move left',
        'de': 'Nach links verschieben'},
    'Move right': {
        'en': 'Move right',
        'de': 'Nach rechts verschieben'},
    'Move up': {
        'en': 'Move up',
        'de': 'Nach oben verschieben'},
    'Move down': {
        'en': 'Move down',
        'de': 'Nach unten verschieben'},
    'Swap with…': {
        'en': 'Swap with…',
        'de': 'Tauschen mit…'},
    'This pane and another change places': {
        'en': 'This pane and another change places',
        'de': 'Dieser Bereich und ein anderer tauschen die Plätze'},
    'The pane is at the left edge already': {
        'en': 'The pane is at the left edge already',
        'de': 'Der Bereich ist schon am linken Rand'},
    'The pane is at the right edge already': {
        'en': 'The pane is at the right edge already',
        'de': 'Der Bereich ist schon am rechten Rand'},
    'The pane is at the top already': {
        'en': 'The pane is at the top already',
        'de': 'Der Bereich ist schon oben'},
    'The pane is at the bottom already': {
        'en': 'The pane is at the bottom already',
        'de': 'Der Bereich ist schon unten'},
    'Pane {number}': {
        'en': 'Pane {number}',
        'de': 'Bereich {number}'},
    "Or drag the pane's grip onto another pane": {
        'en': "Or drag the pane's grip onto another pane",
        'de': 'Oder den Griff des Bereichs auf einen anderen Bereich ziehen'},
    'This pane is the tab itself: move the panes beside it': {
        'en': 'This pane is the tab itself: move the panes beside it',
        'de': 'Dieser Bereich ist der Tab selbst: Verschieben Sie die Bereiche daneben'},
    'It has panes of its own: move or close them first': {
        'en': 'It has panes of its own: move or close them first',
        'de': 'Er hat eigene Bereiche: Verschieben oder schließen Sie diese zuerst'},
    "Only a shell's pane can have a tab of its own": {
        'en': "Only a shell's pane can have a tab of its own",
        'de': 'Nur der Bereich einer Shell kann einen eigenen Tab bekommen'},
    'Its tab is closed: drag it onto a pane of another tab': {
        'en': 'Its tab is closed: drag it onto a pane of another tab',
        'de': 'Sein Tab ist geschlossen: Ziehen Sie ihn auf einen Bereich eines anderen Tabs'},
    'Back as a pane where it was; its command runs on': {
        'en': 'Back as a pane where it was; its command runs on',
        'de': 'Zurück als Bereich, wo er war; sein Befehl läuft weiter'},
    "Not a terminal of the app's tabs": {
        'en': "Not a terminal of the app's tabs",
        'de': 'Kein Terminal der Tabs der App'},
    'Put back into {tab}': {
        'en': 'Put back into {tab}',
        'de': 'Zurück in {tab}'},
    'Put back': {
        'en': 'Put back',
        'de': 'Zurücklegen'},
    'Move to a new tab': {
        'en': 'Move to a new tab',
        'de': 'In einen neuen Tab verschieben'},
    'This pane as a tab of its own; its command runs on': {
        'en': 'This pane as a tab of its own; its command runs on',
        'de': 'Dieser Bereich als eigener Tab; sein Befehl läuft weiter'},
    'Move to a new window': {
        'en': 'Move to a new window',
        'de': 'In ein neues Fenster verschieben'},
    'This pane in a window of its own; its command runs on': {
        'en': 'This pane in a window of its own; its command runs on',
        'de': 'Dieser Bereich in einem eigenen Fenster; sein Befehl läuft weiter'},
    'Pane': {
        'en': 'Pane',
        'de': 'Bereich'},
    'This pane is not on the page': {
        'en': 'This pane is not on the page',
        'de': 'Dieser Bereich ist nicht auf der Seite'},
    "One of the page's own two panes: close the panes beside it": {
        'en': "One of the page's own two panes: close the panes beside it",
        'de': 'Einer der beiden eigenen Bereiche der Seite: Schließen Sie die Bereiche daneben'},
    'The last pane of the page stays here': {
        'en': 'The last pane of the page stays here',
        'de': 'Der letzte Bereich der Seite bleibt hier'},
    "This pane is in the page's own tab": {
        'en': "This pane is in the page's own tab",
        'de': 'Dieser Bereich ist im eigenen Tab der Seite'},
    'This pane is where it came from': {
        'en': 'This pane is where it came from',
        'de': 'Dieser Bereich ist dort, wo er herkam'},
    'Not closed: {why}': {
        'en': 'Not closed: {why}',
        'de': 'Nicht geschlossen: {why}'},
    'A file manager of its own beside this pane, at its folder ({keys})': {
        'en': 'A file manager of its own beside this pane, at its folder ({keys})',
        'de': 'Ein eigener Dateimanager neben diesem Bereich, in seinem Ordner ({keys})'},
    'A file manager of its own below this pane, at its folder ({keys})': {
        'en': 'A file manager of its own below this pane, at its folder ({keys})',
        'de': 'Ein eigener Dateimanager unter diesem Bereich, in seinem Ordner ({keys})'},
    'This pane goes; the one beside it takes its room ({keys})': {
        'en': 'This pane goes; the one beside it takes its room ({keys})',
        'de': 'Dieser Bereich geht; der daneben nimmt seinen Platz ein ({keys})'},
    'This pane as a tab of its own on the page': {
        'en': 'This pane as a tab of its own on the page',
        'de': 'Dieser Bereich als eigener Tab auf der Seite'},
    'This pane in a window of its own': {
        'en': 'This pane in a window of its own',
        'de': 'Dieser Bereich in einem eigenen Fenster'},
    'Files: {path}': {
        'en': 'Files: {path}',
        'de': 'Dateien: {path}'},
    'Back as a pane where it was': {
        'en': 'Back as a pane where it was',
        'de': 'Zurück als Bereich, wo er war'},
    'Input (not from the cache)': {
        'en': 'Input (not from the cache)',
        'de': 'Eingabe (nicht aus dem Cache)'},
    'Input read from the cache': {
        'en': 'Input read from the cache',
        'de': 'Eingabe aus dem Cache gelesen'},
    'Input written to the cache': {
        'en': 'Input written to the cache',
        'de': 'Eingabe in den Cache geschrieben'},
    'of it kept for 1 hour': {
        'en': 'of it kept for 1 hour',
        'de': 'davon für 1 Stunde gehalten'},
    'of it reasoning': {
        'en': 'of it reasoning',
        'de': 'davon Denken (Reasoning)'},
    'Allow the package mirrors for this run': {
        'en': 'Allow the package mirrors for this run',
        'de': 'Die Paketquellen für diesen Lauf erlauben'},
    "Offered on a workbench's question for a package mirror.": {
        'en': "Offered on a workbench's question for a package mirror.",
        'de': 'Angeboten bei einer Frage der Werkbank nach einer Paketquelle.'},
    'Answered already: nothing waits for it.': {
        'en': 'Answered already: nothing waits for it.',
        'de': 'Schon beantwortet: Nichts wartet darauf.'},
    'every package mirror until this sandbox stops: {sets}': {
        'en': 'every package mirror until this sandbox stops: {sets}',
        'de': 'jede Paketquelle, bis diese Sandbox stoppt: {sets}'},
    # weekly review R1-B (0.2.89)
    "Keep it among sandbox-ai's presets": {
        'en': "Keep it among sandbox-ai's presets",
        'de': 'Zu den Vorlagen von sandbox-ai legen'},
    "{path} could not be kept among sandbox-ai's presets: {error}": {
        'en': "{path} could not be kept among sandbox-ai's presets: {error}",
        'de': '{path} ließ sich nicht zu den Vorlagen von sandbox-ai legen: {error}'},
    'The prompts could not be read: {error}': {
        'en': 'The prompts could not be read: {error}',
        'de': 'Die Prompts ließen sich nicht lesen: {error}'},
    'No central {agent} login is stored on {host} yet: Log in… keeps one for every sandbox there.': {
        'en': 'No central {agent} login is stored on {host} yet: Log in… keeps one for every sandbox there.',
        'de': 'Auf {host} ist noch keine zentrale {agent}-Anmeldung gespeichert: Anmelden… speichert eine für jede Sandbox dort.'},
    'No central {agent} login is stored on this computer yet: Log in… keeps one for every sandbox here.': {
        'en': 'No central {agent} login is stored on this computer yet: Log in… keeps one for every sandbox here.',
        'de': 'Auf diesem Rechner ist noch keine zentrale {agent}-Anmeldung gespeichert: Anmelden… speichert eine für jede Sandbox hier.'},
    # weekly review R2-C (0.2.89)
    'permission denied': {
        'en': 'permission denied',
        'de': 'Zugriff verweigert'},
    'not permitted': {
        'en': 'not permitted',
        'de': 'nicht erlaubt'},
    'no space left on the device': {
        'en': 'no space left on the device',
        'de': 'kein Platz mehr auf dem Datenträger'},
    'the disk quota is used up': {
        'en': 'the disk quota is used up',
        'de': 'das Speicherkontingent ist aufgebraucht'},
    'it exists already': {
        'en': 'it exists already',
        'de': 'es gibt es schon'},
    'it is a folder': {
        'en': 'it is a folder',
        'de': 'es ist ein Ordner'},
    'not a folder': {
        'en': 'not a folder',
        'de': 'kein Ordner'},
    'the file system is read-only': {
        'en': 'the file system is read-only',
        'de': 'das Dateisystem ist schreibgeschützt'},
    'the folder is not empty': {
        'en': 'the folder is not empty',
        'de': 'der Ordner ist nicht leer'},
    'the connection was refused': {
        'en': 'the connection was refused',
        'de': 'die Verbindung wurde abgelehnt'},
    'the host cannot be reached': {
        'en': 'the host cannot be reached',
        'de': 'der Host ist nicht erreichbar'},
    'the name is too long': {
        'en': 'the name is too long',
        'de': 'der Name ist zu lang'},
    'too many symbolic links': {
        'en': 'too many symbolic links',
        'de': 'zu viele symbolische Links'},
    'it is in use': {
        'en': 'it is in use',
        'de': 'es wird gerade benutzt'},
    'The service was removed.': {
        'en': 'The service was removed.',
        'de': 'Der Dienst wurde entfernt.'},
    "its policy or the run's security mode allows only a deny": {
        'en': "its policy or the run's security mode allows only a deny",
        'de': 'seine Richtlinie oder der Sicherheitsmodus des Laufs lässt nur ein Ablehnen zu'},
    'Open anyway, past Tor': {
        'en': 'Open anyway, past Tor',
        'de': 'Trotzdem öffnen, an Tor vorbei'},
    'Open anyway, past the VPN or Tor': {
        'en': 'Open anyway, past the VPN or Tor',
        'de': 'Trotzdem öffnen, am VPN oder an Tor vorbei'},
    'Copy without the limit?': {
        'en': 'Copy without the limit?',
        'de': 'Ohne Begrenzung kopieren?'},
    'Move without the limit?': {
        'en': 'Move without the limit?',
        'de': 'Ohne Begrenzung verschieben?'},
    'Copy without the limit': {
        'en': 'Copy without the limit',
        'de': 'Ohne Begrenzung kopieren'},
    'Move without the limit': {
        'en': 'Move without the limit',
        'de': 'Ohne Begrenzung verschieben'},
    '{list}: more than a copy or move takes at once ({size}, {count} files and folders) - it was stopped, nothing of it is there. Go on without the limit? It may take long and fill the disk there; Cancel stops it.': {
        'en': '{list}: more than a copy or move takes at once ({size}, {count} files and folders) - it was stopped, nothing of it is there. Go on without the limit? It may take long and fill the disk there; Cancel stops it.',
        'de': '{list}: mehr, als ein Kopieren oder Verschieben auf einmal nimmt ({size}, {count} Dateien und Ordner) - es wurde angehalten, nichts davon ist dort. Ohne Begrenzung weitermachen? Das kann lange dauern und den Datenträger dort füllen; Abbrechen hält es an.'},
    'Delete without the limit?': {
        'en': 'Delete without the limit?',
        'de': 'Ohne Begrenzung löschen?'},
    'Delete without the limit': {
        'en': 'Delete without the limit',
        'de': 'Ohne Begrenzung löschen'},
    '{list}: more than {count} files and folders - nothing of it was deleted. Delete it anyway, without the limit? It may take long; Cancel stops it (what is deleted by then stays deleted).': {
        'en': '{list}: more than {count} files and folders - nothing of it was deleted. Delete it anyway, without the limit? It may take long; Cancel stops it (what is deleted by then stays deleted).',
        'de': '{list}: mehr als {count} Dateien und Ordner - nichts davon wurde gelöscht. Trotzdem löschen, ohne Begrenzung? Das kann lange dauern; Abbrechen hält es an (was bis dahin gelöscht ist, bleibt gelöscht).'},
    'Copy a large file first?': {
        'en': 'Copy a large file first?',
        'de': 'Eine große Datei zuerst kopieren?'},
    'Copy and open': {
        'en': 'Copy and open',
        'de': 'Kopieren und öffnen'},
    '{name} is {size}: a remote file is copied to a private folder of this machine first, which may take a while. Copy it and open it?': {
        'en': '{name} is {size}: a remote file is copied to a private folder of this machine first, which may take a while. Copy it and open it?',
        'de': '{name} ist {size} groß: Eine entfernte Datei wird zuerst in einen privaten Ordner dieses Rechners kopiert, was eine Weile dauern kann. Kopieren und öffnen?'},
    'orphaned': {
        'en': 'orphaned',
        'de': 'verwaist'},
    'Your home folder on the host, outside every sandbox.': {
        'en': 'Your home folder on the host, outside every sandbox.',
        'de': 'Ihr Home-Ordner auf dem Host, außerhalb jeder Sandbox.'},
    '[sandbox-ai: error: {text}]': {
        'en': '[sandbox-ai: error: {text}]',
        'de': '[sandbox-ai: Fehler: {text}]'},
    'Shell on {host}': {
        'en': 'Shell on {host}',
        'de': 'Shell auf {host}'},
    'A shell of yours on {host}, outside every sandbox, in your home folder there: a tab of the Terminals page': {
        'en': 'A shell of yours on {host}, outside every sandbox, in your home folder there: a tab of the Terminals page',
        'de': 'Eine eigene Shell auf {host}, außerhalb jeder Sandbox, in Ihrem Home-Ordner dort: ein Tab der Seite Terminals'},
    'Shell on this machine': {
        'en': 'Shell on this machine',
        'de': 'Shell auf diesem Rechner'},
    'A shell of yours on this machine, outside every sandbox, in your home folder: a tab of the Terminals page': {
        'en': 'A shell of yours on this machine, outside every sandbox, in your home folder: a tab of the Terminals page',
        'de': 'Eine eigene Shell auf diesem Rechner, außerhalb jeder Sandbox, in Ihrem Home-Ordner: ein Tab der Seite Terminals'},
    'Nothing done': {
        'en': 'Nothing done',
        'de': 'Nichts getan'},
    'It is no longer listed: nothing was done.': {
        'en': 'It is no longer listed: nothing was done.',
        'de': 'Es ist nicht mehr aufgeführt: Es wurde nichts getan.'},
    'Show log': {
        'en': 'Show log',
        'de': 'Protokoll zeigen'},
    'the disk is full': {
        'en': 'the disk is full',
        'de': 'die Festplatte ist voll'},
    'its clean-up could not remove its pod': {
        'en': 'its clean-up could not remove its pod',
        'de': 'sein Aufräumen konnte seinen Pod nicht entfernen'},
    'a stop had to kill its supervisor': {
        'en': 'a stop had to kill its supervisor',
        'de': 'ein Stopp musste seinen Supervisor beenden (kill)'},
    'the machine was shutting down': {
        'en': 'the machine was shutting down',
        'de': 'der Rechner fuhr herunter'},
    'its supervisor got a signal': {
        'en': 'its supervisor got a signal',
        'de': 'sein Supervisor bekam ein Signal'},
    'its supervisor crashed': {
        'en': 'its supervisor crashed',
        'de': 'sein Supervisor ist abgestürzt'},
    'its supervisor failed': {
        'en': 'its supervisor failed',
        'de': 'sein Supervisor ist gescheitert'},
    'its supervisor was killed': {
        'en': 'its supervisor was killed',
        'de': 'sein Supervisor wurde beendet (kill)'},
    'it was ended with the app or terminal that started it': {
        'en': 'it was ended with the app or terminal that started it',
        'de': 'er wurde mit der App oder dem Terminal beendet, die ihn gestartet hat'},
    'the machine restarted': {
        'en': 'the machine restarted',
        'de': 'der Rechner wurde neu gestartet'},
    'cause unknown': {
        'en': 'cause unknown',
        'de': 'Ursache unbekannt'},
    'Since {when}': {
        'en': 'Since {when}',
        'de': 'Seit {when}'},
    '{name} runs without its supervisor: {why}': {
        'en': '{name} runs without its supervisor: {why}',
        'de': '{name} läuft ohne seinen Supervisor: {why}'},
    '{name} runs without its supervisor': {
        'en': '{name} runs without its supervisor',
        'de': '{name} läuft ohne seinen Supervisor'},
    'probably {why}': {
        'en': 'probably {why}',
        'de': 'vermutlich {why}'},
    'First seen orphaned at {when}': {
        'en': 'First seen orphaned at {when}',
        'de': 'Zuerst verwaist gesehen am {when}'},
    '{count} starts on {host} run without their supervisor': {
        'en': '{count} starts on {host} run without their supervisor',
        'de': '{count} Starts auf {host} laufen ohne ihren Supervisor'},
    '{name}: {why}': {
        'en': '{name}: {why}',
        'de': '{name}: {why}'},
    "What to do: on the Sessions page, each one's Why… says more; save your work in it, then Stop and Resume it": {
        'en': "What to do: on the Sessions page, each one's Why… says more; save your work in it, then Stop and Resume it",
        'de': 'Was tun: Auf der Seite Sitzungen sagt Warum… bei jedem mehr; Arbeit darin sichern, dann Stoppen und Fortsetzen'},
    'It runs on without its supervisor and keeps no HOME (started with --no-keep): a resume cannot continue it. Save your work in it, then Stop ends it.': {
        'en': 'It runs on without its supervisor and keeps no HOME (started with --no-keep): a resume cannot continue it. Save your work in it, then Stop ends it.',
        'de': 'Es läuft ohne seinen Supervisor weiter und behält kein HOME (mit --no-keep gestartet): Fortsetzen kann es nicht weiterführen. Sichern Sie Ihre Arbeit darin, dann beendet Stopp es.'},
    'Resume {name}? It runs on without its supervisor: what runs in it now ends first (save your work in it), then it starts again with its kept HOME.': {
        'en': 'Resume {name}? It runs on without its supervisor: what runs in it now ends first (save your work in it), then it starts again with its kept HOME.',
        'de': '{name} fortsetzen? Es läuft ohne seinen Supervisor weiter: Was jetzt darin läuft, endet zuerst (sichern Sie Ihre Arbeit darin), dann startet es mit seinem behaltenen HOME neu.'},
}
