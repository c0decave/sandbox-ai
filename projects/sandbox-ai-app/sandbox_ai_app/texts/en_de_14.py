"""English and German texts of the app, part 14 (i18n.TEXTS: every entry has both). HTTP/3 in the wire view; a host's
SSH failure fixed from here (ssh_offer.py).

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == HTTP/3 in the wire view (wire_view.py: the note "h3") ==
    "HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway received them, then the HTTP/1.1 it sent on to the server.": {
        'en': "HTTP/3 (QUIC connection {connection}, stream {stream}): first the frames as the proxy's gateway received them, then the HTTP/1.1 it sent on to the server.",
        'de': 'HTTP/3 (QUIC-Verbindung {connection}, Stream {stream}): zuerst die Frames, wie das Gateway des Proxys sie empfing, dann das HTTP/1.1, das er an den Server weiterschickte.',
    },
    "HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received them.": {
        'en': "HTTP/3 (QUIC connection {connection}, stream {stream}): the frames as the proxy's gateway received them.",
        'de': 'HTTP/3 (QUIC-Verbindung {connection}, Stream {stream}): die Frames, wie das Gateway des Proxys sie empfing.',
    },
    'The stream was reset ({code}).': {
        'en': 'The stream was reset ({code}).',
        'de': 'Der Stream wurde abgebrochen ({code}).',
    },
    # == a host's SSH failure fixed from here (ssh_offer.py: a changed host key, a refused key, no sandbox-ai) ==
    'Host key of {host} changed': {
        'en': 'Host key of {host} changed',
        'de': 'Host-Schlüssel von {host} geändert'},
    'The host key of {host} changed. This can be an attack: someone between this machine and {host}. Trust the new key only if you know why it changed (the host was set up anew, a new machine).': {
        'en': 'The host key of {host} changed. This can be an attack: someone between this machine and {host}. Trust the new key only if you know why it changed (the host was set up anew, a new machine).',
        'de': 'Der Host-Schlüssel von {host} hat sich geändert. Das kann ein Angriff sein: jemand zwischen diesem Rechner und {host}. Vertrauen Sie dem neuen Schlüssel nur, wenn Sie wissen, warum er sich geändert hat (der Host wurde neu eingerichtet, ein neuer Rechner).'},
    'Known until now:': {
        'en': 'Known until now:',
        'de': 'Bisher bekannt:'},
    'Shown now:': {
        'en': 'Shown now:',
        'de': 'Jetzt gezeigt:'},
    'Trust the new key': {
        'en': 'Trust the new key',
        'de': 'Dem neuen Schlüssel vertrauen'},
    'The host key of {host} is trusted.': {
        'en': 'The host key of {host} is trusted.',
        'de': 'Dem Host-Schlüssel von {host} wird vertraut.'},
    'SSH key for {host}': {
        'en': 'SSH key for {host}',
        'de': 'SSH-Schlüssel für {host}'},
    '{host} needs the SSH key {file}, which is locked with a passphrase. Passphrase of {file}:': {
        'en': '{host} needs the SSH key {file}, which is locked with a passphrase. Passphrase of {file}:',
        'de': '{host} braucht den SSH-Schlüssel {file}, der mit einer Passphrase gesperrt ist. Passphrase von {file}:'},
    'Unlock the SSH key': {
        'en': 'Unlock the SSH key',
        'de': 'SSH-Schlüssel entsperren'},
    'Wrong passphrase.': {
        'en': 'Wrong passphrase.',
        'de': 'Falsche Passphrase.'},
    "{host} does not take this machine's SSH key {file}. To set it up there, type your password on {host} once (used for this login only, never kept):": {
        'en': "{host} does not take this machine's SSH key {file}. To set it up there, type your password on {host} once (used for this login only, never kept):",
        'de': '{host} nimmt den SSH-Schlüssel {file} dieses Rechners nicht an. Um ihn dort einzurichten, geben Sie einmal Ihr Passwort auf {host} ein (nur für diese Anmeldung verwendet, nie gespeichert):'},
    '{host} refused the SSH login, and this machine has no SSH key yet. To make one (~/.ssh/id_ed25519) and set it up there, type your password on {host} once (used for this login only, never kept):': {
        'en': '{host} refused the SSH login, and this machine has no SSH key yet. To make one (~/.ssh/id_ed25519) and set it up there, type your password on {host} once (used for this login only, never kept):',
        'de': '{host} hat die SSH-Anmeldung abgelehnt, und dieser Rechner hat noch keinen SSH-Schlüssel. Um einen zu erzeugen (~/.ssh/id_ed25519) und dort einzurichten, geben Sie einmal Ihr Passwort auf {host} ein (nur für diese Anmeldung verwendet, nie gespeichert):'},
    'Set up the key on {host}': {
        'en': 'Set up the key on {host}',
        'de': 'Schlüssel auf {host} einrichten'},
    'Set up the key': {
        'en': 'Set up the key',
        'de': 'Schlüssel einrichten'},
    'Wrong password.': {
        'en': 'Wrong password.',
        'de': 'Falsches Passwort.'},
    'The public part of the SSH key {file} cannot be read (no {file}.pub, and the key has a passphrase).': {
        'en': 'The public part of the SSH key {file} cannot be read (no {file}.pub, and the key has a passphrase).',
        'de': 'Der öffentliche Teil des SSH-Schlüssels {file} kann nicht gelesen werden (kein {file}.pub, und der Schlüssel hat eine Passphrase).'},
    "sandbox-ai is not installed on {host}. Install it there from this machine's copy?": {
        'en': "sandbox-ai is not installed on {host}. Install it there from this machine's copy?",
        'de': 'sandbox-ai ist auf {host} nicht installiert. Dort aus der Kopie dieses Rechners installieren?'},
    'The new host key of {host} is trusted.': {
        'en': 'The new host key of {host} is trusted.',
        'de': 'Der neue Host-Schlüssel von {host} ist vertraut.'},
    'The SSH key is unlocked.': {
        'en': 'The SSH key is unlocked.',
        'de': 'Der SSH-Schlüssel ist entsperrt.'},
    'The key is set up on {host}.': {
        'en': 'The key is set up on {host}.',
        'de': 'Der Schlüssel ist auf {host} eingerichtet.'},
    'sandbox-ai is installed on {host}.': {
        'en': 'sandbox-ai is installed on {host}.',
        'de': 'sandbox-ai ist auf {host} installiert.'},
    'The secrets are unlocked.': {
        'en': 'The secrets are unlocked.',
        'de': 'Die Geheimnisse sind entsperrt.'},
    'sandbox-ai is updated.': {
        'en': 'sandbox-ai is updated.',
        'de': 'sandbox-ai ist aktualisiert.'},
    'Git identity': {
        'en': 'Git identity',
        'de': 'Git-Identität'},
    'Your name for Git commits on {host}:': {
        'en': 'Your name for Git commits on {host}:',
        'de': 'Ihr Name für Git-Commits auf {host}:'},
    'Your e-mail address for Git commits on {host}:': {
        'en': 'Your e-mail address for Git commits on {host}:',
        'de': 'Ihre E-Mail-Adresse für Git-Commits auf {host}:'},
    'set your Git name and e-mail address': {
        'en': 'set your Git name and e-mail address',
        'de': 'Git-Namen und E-Mail-Adresse setzen'},
    'sandbox-ai is not installed on {host}.': {
        'en': 'sandbox-ai is not installed on {host}.',
        'de': 'sandbox-ai ist auf {host} nicht installiert.'},
    'sandbox-ai on {host} is a checkout ({path}), which is not updated from here.': {
        'en': 'sandbox-ai on {host} is a checkout ({path}), which is not updated from here.',
        'de': 'sandbox-ai auf {host} ist ein Checkout ({path}), der von hier nicht aktualisiert wird.'},
    "Install sandbox-ai on {host} from this machine's copy instead? The checkout stays as it is.": {
        'en': "Install sandbox-ai on {host} from this machine's copy instead? The checkout stays as it is.",
        'de': 'sandbox-ai stattdessen aus der Kopie dieses Rechners auf {host} installieren? Der Checkout bleibt, wie er ist.'},
    'Optimize on {host}…': {
        'en': 'Optimize on {host}…',
        'de': 'Auf {host} optimieren…'},
    'Not moved': {
        'en': 'Not moved',
        'de': 'Nicht verschoben'},
    'Not moved: {host} has too little room for its state.': {
        'en': 'Not moved: {host} has too little room for its state.',
        'de': 'Nicht verschoben: {host} hat zu wenig Platz für ihren Zustand.'},
    'Not copied: {host} has too little room for its state.': {
        'en': 'Not copied: {host} has too little room for its state.',
        'de': 'Nicht kopiert: {host} hat zu wenig Platz für ihren Zustand.'},
    'The MCP server {name} needs its token{where}. It is kept as the secret {secret} and never shown or logged.': {
        'en': 'The MCP server {name} needs its token{where}. It is kept as the secret {secret} and never shown or logged.',
        'de': 'Der MCP-Server {name} braucht sein Token{where}. Es wird als Secret {secret} aufbewahrt und nie angezeigt oder protokolliert.'},
    "Remove this machine's sandbox-ai? It is the one the app runs from: the app ends working once it is gone. The terminal shows what goes and asks once more.": {
        'en': "Remove this machine's sandbox-ai? It is the one the app runs from: the app ends working once it is gone. The terminal shows what goes and asks once more.",
        'de': 'sandbox-ai dieses Rechners entfernen? Die App läuft daraus: Sobald es weg ist, arbeitet sie nicht mehr. Das Terminal zeigt, was entfernt wird, und fragt noch einmal.'},
    'Uninstall sandbox-ai': {
        'en': 'Uninstall sandbox-ai',
        'de': 'sandbox-ai deinstallieren'},
    'Uninstall with its data': {
        'en': 'Uninstall with its data',
        'de': 'Mit seinen Daten deinstallieren'},
    'Unlock the secrets on {host}': {
        'en': 'Unlock the secrets on {host}',
        'de': 'Secrets auf {host} entsperren'},
    'Quit it and start this one': {
        'en': 'Quit it and start this one',
        'de': 'Beenden und diese starten'},
    'Image variant {names}: no recipe of that name.': {
        'en': 'Image variant {names}: no recipe of that name.',
        'de': 'Image-Variante {names}: kein Rezept dieses Namens.'},
    'VPN profile {names}: it needs its keys or login.': {
        'en': 'VPN profile {names}: it needs its keys or login.',
        'de': 'VPN-Profil {names}: Es braucht seine Schlüssel oder seinen Login.'},
    'Make it now': {
        'en': 'Make it now',
        'de': 'Jetzt anlegen'},
    '{named} is still running (from {path}, process {pid}) and is too old to make way by itself. Quit it now? Its terminal tabs end with it.': {
        'en': '{named} is still running (from {path}, process {pid}) and is too old to make way by itself. Quit it now? Its terminal tabs end with it.',
        'de': '{named} läuft noch (aus {path}, Prozess {pid}) und ist zu alt, um selbst Platz zu machen. Jetzt beenden? Ihre Terminal-Tabs enden mit ihr.'},
    "Install QtWebEngine into the app's Python now? The app is restarted afterwards.": {
        'en': "Install QtWebEngine into the app's Python now? The app is restarted afterwards.",
        'de': 'QtWebEngine jetzt in das Python der App installieren? Die App wird danach neu gestartet.'},
    "No terminal emulator found, and the app's own terminal tabs need QtWebEngine, which is not installed.": {
        'en': "No terminal emulator found, and the app's own terminal tabs need QtWebEngine, which is not installed.",
        'de': 'Kein Terminal-Emulator gefunden, und die eigenen Terminal-Tabs der App brauchen QtWebEngine, das nicht installiert ist.'},
    "The app's browser needs QtWebEngine, which is not installed.": {
        'en': "The app's browser needs QtWebEngine, which is not installed.",
        'de': 'Der Browser der App braucht QtWebEngine, das nicht installiert ist.'},
}
