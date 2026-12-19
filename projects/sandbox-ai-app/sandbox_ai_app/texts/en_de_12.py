"""English and German texts of the app, part 12 of 13 (i18n.TEXTS: every entry has both). Operator mode, review 2 (docs/reviews/operator-2026-11-26-2.md): closing with wo...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == Operator mode, review 2 (docs/reviews/operator-2026-11-26-2.md): closing with work in it, bounded answers ==
    '(the first {count} characters left out)': {
        'en': '(the first {count} characters left out)',
        'de': '(die ersten {count} Zeichen ausgelassen)'},
    'Its file manager still copies: stop the copy and close it?': {
        'en': 'Its file manager still copies: stop the copy and close it?',
        'de': 'Sein Dateimanager kopiert noch: das Kopieren abbrechen und ihn schließen?'},
    'Stop and close': {
        'en': 'Stop and close',
        'de': 'Abbrechen und schließen'},
    # == your own privacy rules as a default (privacy_rules, 2026-11-26) ==
    "Your privacy rules": {
        'en': "Your privacy rules",
        'de': "Ihre Datenschutzregeln"},
    "none: the built-in and derived rules only": {
        'en': "none: the built-in and derived rules only",
        'de': "keine: nur die eingebauten und abgeleiteten Regeln"},
    "A folder outside every workspace with global.rules.toml and PROJECT.rules.toml (scrub_guard's format). Pushes and what agents publish through an API are checked against it, for every start (privacy_rules in {path}; --privacy-rules wins).": {
        'en': "A folder outside every workspace with global.rules.toml and PROJECT.rules.toml (scrub_guard's format). Pushes and what agents publish through an API are checked against it, for every start (privacy_rules in {path}; --privacy-rules wins).",
        'de': "Ein Ordner außerhalb jedes Arbeitsordners mit global.rules.toml und PROJECT.rules.toml (Format von scrub_guard). Pushes und was Agenten über eine API veröffentlichen, werden bei jedem Start damit geprüft (privacy_rules in {path}; --privacy-rules geht vor)."},
    "Stop using your privacy rules in {folder}? Pushes and published texts are then checked with the built-in and derived rules only.": {
        'en': "Stop using your privacy rules in {folder}? Pushes and published texts are then checked with the built-in and derived rules only.",
        'de': "Ihre Datenschutzregeln in {folder} nicht mehr verwenden? Pushes und veröffentlichte Texte werden dann nur mit den eingebauten und abgeleiteten Regeln geprüft."},
    "your own privacy rules in {folder} no longer used": {
        'en': "your own privacy rules in {folder} no longer used",
        'de': "Ihre eigenen Datenschutzregeln in {folder} nicht mehr verwendet"},
    # == the publish check and the pre-check of the privacy rules (2026-11-26) ==
    "publishing stopped by the privacy check": {
        'en': "publishing stopped by the privacy check",
        'de': "Veröffentlichen durch die Datenschutzprüfung angehalten"},
    "the agent probed the privacy rules": {
        'en': "the agent probed the privacy rules",
        'de': "der Agent hat die Datenschutzregeln abgefragt"},
    "{count} texts to {target} stopped or flagged by the privacy check in the last minute": {
        'en': "{count} texts to {target} stopped or flagged by the privacy check in the last minute",
        'de': "{count} Texte an {target} in der letzten Minute von der Datenschutzprüfung angehalten oder markiert"},
    "the agent asked the privacy pre-check {count} times in the last minute": {
        'en': "the agent asked the privacy pre-check {count} times in the last minute",
        'de': "der Agent hat die Datenschutz-Vorprüfung in der letzten Minute {count}-mal gefragt"},
    'you only': {
        'en': 'you only',
        'de': 'nur Sie'},
    'This run was started without it, by a sandbox-ai that cannot add one while it runs: Restart with it starts the session again with its browser (its conversation continues).': {
        'en': 'This run was started without it, by a sandbox-ai that cannot add one while it runs: Restart with it starts the session again with its browser (its conversation continues).',
        'de': 'Dieser Lauf wurde ohne ihn gestartet, von einem sandbox-ai, das ihn im Lauf nicht hinzufügen kann: Mit neu starten startet die Sitzung mit ihrem Browser neu (ihre Unterhaltung geht weiter).'},
    'Chromium': {
        'en': 'Chromium',
        'de': 'Chromium'},
    'Firefox ESR': {
        'en': 'Firefox ESR',
        'de': 'Firefox ESR'},
    'You only (the agent cannot reach it)': {
        'en': 'You only (the agent cannot reach it)',
        'de': 'Nur Sie (der Agent erreicht ihn nicht)'},
    'The agent (through its control port in the sandbox)': {
        'en': 'The agent (through its control port in the sandbox)',
        'de': 'Der Agent (über seinen Steuerungs-Port in der Sandbox)'},
    'You and the agent': {
        'en': 'You and the agent',
        'de': 'Sie und der Agent'},
    'It is paused: resume it first, then start its browser.': {
        'en': 'It is paused: resume it first, then start its browser.',
        'de': 'Sie ist angehalten: Erst fortsetzen, dann ihren Browser starten.'},
    '{kind}, for {who}': {
        'en': '{kind}, for {who}',
        'de': '{kind}, für {who}'},
    'Start the browser of {start}': {
        'en': 'Start the browser of {start}',
        'de': 'Browser von {start} starten'},
    '{start} has no browser yet: start it now ({shown})? It runs beside the agent, on its network, and goes with the run.': {
        'en': '{start} has no browser yet: start it now ({shown})? It runs beside the agent, on its network, and goes with the run.',
        'de': '{start} hat noch keinen Browser: jetzt starten ({shown})? Er läuft neben dem Agenten, in dessen Netz, und endet mit dem Lauf.'},
    'Starting its browser… (a minute at most)': {
        'en': 'Starting its browser… (a minute at most)',
        'de': 'Ihr Browser startet… (höchstens eine Minute)'},
    "The browser's image is not built on {host} yet. Build it now (some minutes, in a terminal tab), then start the browser?": {
        'en': "The browser's image is not built on {host} yet. Build it now (some minutes, in a terminal tab), then start the browser?",
        'de': 'Das Image des Browsers ist auf {host} noch nicht gebaut. Jetzt bauen (einige Minuten, in einem Terminal-Tab) und dann den Browser starten?'},
    'Only you see and use it; the agent reaches nothing of it.': {
        'en': 'Only you see and use it; the agent reaches nothing of it.',
        'de': 'Nur Sie sehen und bedienen ihn; der Agent erreicht nichts davon.'},
    'The agent drives it; you do not see it.': {
        'en': 'The agent drives it; you do not see it.',
        'de': 'Der Agent steuert ihn; Sie sehen ihn nicht.'},
    'You and the agent: whatever you sign in to there, the agent can use.': {
        'en': 'You and the agent: whatever you sign in to there, the agent can use.',
        'de': 'Sie und der Agent: Wo Sie sich dort anmelden, kann der Agent es nutzen.'},
    'Start its browser now': {
        'en': 'Start its browser now',
        'de': 'Ihren Browser jetzt starten'},
    'Other browser…': {
        'en': 'Other browser…',
        'de': 'Anderer Browser…'},
    'Its browser did not start: {why}': {
        'en': 'Its browser did not start: {why}',
        'de': 'Ihr Browser ist nicht gestartet: {why}'},
    "Show the selected sandbox's own browser (--browser) as a tab in Terminals, beside its terminal: its display, your mouse and keyboard; it takes the sandbox's exit. A running session without one: start it now": {
        'en': "Show the selected sandbox's own browser (--browser) as a tab in Terminals, beside its terminal: its display, your mouse and keyboard; it takes the sandbox's exit. A running session without one: start it now",
        'de': 'Den eigenen Browser der gewählten Sandbox (--browser) als Tab in Terminals zeigen, neben ihrem Terminal: sein Bildschirm, Ihre Maus und Tastatur; er nimmt den Ausgang der Sandbox. Eine laufende Sitzung ohne ihn: jetzt starten'},
    "This session's options have the browser, but this run was started without it: Start its browser now starts it.": {
        'en': "This session's options have the browser, but this run was started without it: Start its browser now starts it.",
        'de': 'Die Optionen dieser Sitzung haben den Browser, aber dieser Lauf wurde ohne ihn gestartet: Ihren Browser jetzt starten startet ihn.'},
    'It has no browser yet: a click offers to start it now.': {
        'en': 'It has no browser yet: a click offers to start it now.',
        'de': 'Sie hat noch keinen Browser: Ein Klick bietet an, ihn jetzt zu starten.'},
    'This run has no browser yet. Start it now: it runs beside the agent, on its network, and goes with the run.': {
        'en': 'This run has no browser yet. Start it now: it runs beside the agent, on its network, and goes with the run.',
        'de': 'Dieser Lauf hat noch keinen Browser. Jetzt starten: Er läuft neben dem Agenten, in dessen Netz, und endet mit dem Lauf.'},
    'Add a service to {start}': {
        'en': 'Add a service to {start}',
        'de': 'Service zu {start} hinzufügen'},
    'Service': {
        'en': 'Service',
        'de': 'Service'},
    'Started beside the agent now, as a start with --service starts it; the agent learns of it from its intro.': {
        'en': 'Started beside the agent now, as a start with --service starts it; the agent learns of it from its intro.',
        'de': 'Jetzt neben dem Agenten gestartet, wie ein Start mit --service ihn startet; der Agent erfährt es aus seinem Intro.'},
    'Services': {
        'en': 'Services',
        'de': 'Services'},
    'Which service of {name} ends now?': {
        'en': 'Which service of {name} ends now?',
        'de': 'Welcher Service von {name} endet jetzt?'},
    'No service was added to {name} while it runs (a service of its start ends with it).': {
        'en': 'No service was added to {name} while it runs (a service of its start ends with it).',
        'de': '{name} wurde im Lauf kein Service hinzugefügt (ein Service seines Starts endet mit ihm).'},
    'The service did not start: {why}': {
        'en': 'The service did not start: {why}',
        'de': 'Der Service ist nicht gestartet: {why}'},
    'The service was not removed: {why}': {
        'en': 'The service was not removed: {why}',
        'de': 'Der Service wurde nicht entfernt: {why}'},
    'Add a service…': {
        'en': 'Add a service…',
        'de': 'Service hinzufügen…'},
    'Start a service (--service) beside the selected running session now: one of its own options, or one you name (sandbox-ai service add)': {
        'en': 'Start a service (--service) beside the selected running session now: one of its own options, or one you name (sandbox-ai service add)',
        'de': 'Einen Service (--service) jetzt neben der gewählten laufenden Sitzung starten: einen ihrer eigenen Optionen oder einen, den Sie nennen (sandbox-ai service add)'},
    'Remove a service…': {
        'en': 'Remove a service…',
        'de': 'Service entfernen…'},
    'End a service added while the selected session runs (sandbox-ai service remove)': {
        'en': 'End a service added while the selected session runs (sandbox-ai service remove)',
        'de': 'Einen im Lauf der gewählten Sitzung hinzugefügten Service beenden (sandbox-ai service remove)'},
    'A service (--service) beside this sandbox now: one of its own options, or one you name (sandbox-ai service add)': {
        'en': 'A service (--service) beside this sandbox now: one of its own options, or one you name (sandbox-ai service add)',
        'de': 'Ein Service (--service) jetzt neben dieser Sandbox: einer ihrer eigenen Optionen oder einer, den Sie nennen (sandbox-ai service add)'},
    'End a service added while it runs (sandbox-ai service remove)': {
        'en': 'End a service added while it runs (sandbox-ai service remove)',
        'de': 'Einen im Lauf hinzugefügten Service beenden (sandbox-ai service remove)'},
    'NAME:image=IMAGE,port=PORT': {
        'en': 'NAME:image=IMAGE,port=PORT',
        'de': 'NAME:image=IMAGE,port=PORT'},
    # == a push with warnings: Allow always (this repository, these warnings; 2026-12-02) ==
    'allowed: a push to one repository with this warning': {
        'en': 'allowed: a push to one repository with this warning',
        'de': 'erlaubt: ein Push in ein Repository mit dieser Warnung'},
    'pushes to {repository} with the warning {rule}': {
        'en': 'pushes to {repository} with the warning {rule}',
        'de': 'Pushes nach {repository} mit der Warnung {rule}'},
    '(new warnings, not covered by what is allowed always for this repository: {rules})': {
        'en': '(new warnings, not covered by what is allowed always for this repository: {rules})',
        'de': '(neue Warnungen, nicht abgedeckt von dem, was für dieses Repository immer erlaubt ist: {rules})'},
    'Allow always remembers this repository and these warnings for the project: a later push to it with other warnings asks again.': {
        'en': 'Allow always remembers this repository and these warnings for the project: a later push to it with other warnings asks again.',
        'de': 'Immer erlauben merkt sich dieses Repository und diese Warnungen für das Projekt: ein späterer Push dorthin mit anderen Warnungen fragt erneut.'},
    # == your own privacy rules on every write (privacy_writes, 2026-11-27) ==
    'allowed: a privacy warning to one host': {
        'en': 'allowed: a privacy warning to one host',
        'de': 'erlaubt: eine Datenschutz-Warnung an einen Host'},
    'the writes the privacy check asks about ({value})': {
        'en': 'the writes the privacy check asks about ({value})',
        'de': 'die Schreibzugriffe, bei denen die Datenschutzprüfung fragt ({value})'},
    'Resume writes…': {
        'en': 'Resume writes…',
        'de': 'Schreiben fortsetzen…'},
    'Resume writes': {
        'en': 'Resume writes',
        'de': 'Schreiben fortsetzen'},
    'Its writes are not paused.': {
        'en': 'Its writes are not paused.',
        'de': 'Seine Schreibzugriffe sind nicht angehalten.'},
    'Let it write again now (sandbox-ai net resume-writes): its writes were paused after repeated refusals by the privacy check': {
        'en': 'Let it write again now (sandbox-ai net resume-writes): its writes were paused after repeated refusals by the privacy check',
        'de': 'Jetzt wieder schreiben lassen (sandbox-ai net resume-writes): Seine Schreibzugriffe wurden nach wiederholten Ablehnungen durch die Datenschutzprüfung angehalten'},
    'Resume the writes of {run}': {
        'en': 'Resume the writes of {run}',
        'de': 'Schreibzugriffe von {run} fortsetzen'},
    'Let {run} write again now? Its writes were paused after repeated refusals by the privacy check; they are checked again at once.': {
        'en': 'Let {run} write again now? Its writes were paused after repeated refusals by the privacy check; they are checked again at once.',
        'de': '{run} jetzt wieder schreiben lassen? Seine Schreibzugriffe wurden nach wiederholten Ablehnungen durch die Datenschutzprüfung angehalten; sie werden sofort wieder geprüft.'},
    'Writes paused by the privacy check until {until}': {
        'en': 'Writes paused by the privacy check until {until}',
        'de': 'Schreibzugriffe von der Datenschutzprüfung angehalten bis {until}'},
    'every write (the default)': {
        'en': 'every write (the default)',
        'de': 'jeder Schreibzugriff (Standard)'},
    'publishing only': {
        'en': 'publishing only',
        'de': 'nur Veröffentlichen'},
    'Privacy warnings asked on': {
        'en': 'Privacy warnings asked on',
        'de': 'Datenschutz-Warnungen erfragt bei'},
    "Every write (the default): a warning in anything the agent sends to a public host is asked about. Publishing only: just issues, comments, releases, files and packages; other writes' warnings are logged. Blocking findings are refused either way (privacy_writes in {path}; --privacy-writes wins).": {
        'en': "Every write (the default): a warning in anything the agent sends to a public host is asked about. Publishing only: just issues, comments, releases, files and packages; other writes' warnings are logged. Blocking findings are refused either way (privacy_writes in {path}; --privacy-writes wins).",
        'de': 'Jeder Schreibzugriff (Standard): Eine Warnung in allem, was der Agent an einen öffentlichen Host sendet, wird erfragt. Nur Veröffentlichen: Issues, Kommentare, Releases, Dateien und Pakete; die Warnungen anderer Schreibzugriffe werden protokolliert. Blockierende Funde werden in beiden Fällen abgelehnt (privacy_writes in {path}; --privacy-writes geht vor).'},
    "Ask about privacy warnings only on publishing endpoints? Warnings in the agents' other writes are then only logged.": {
        'en': "Ask about privacy warnings only on publishing endpoints? Warnings in the agents' other writes are then only logged.",
        'de': 'Datenschutz-Warnungen nur bei Veröffentlichungs-Endpunkten erfragen? Warnungen in den anderen Schreibzugriffen der Agenten werden dann nur protokolliert.'},
    'Publishing only': {
        'en': 'Publishing only',
        'de': 'Nur Veröffentlichen'},
    'privacy warnings asked on publishing endpoints only': {
        'en': 'privacy warnings asked on publishing endpoints only',
        'de': 'Datenschutz-Warnungen nur bei Veröffentlichungs-Endpunkten erfragt'},
    "the agent's writes are paused by the privacy check": {
        'en': "the agent's writes are paused by the privacy check",
        'de': 'die Schreibzugriffe des Agenten sind von der Datenschutzprüfung angehalten'},
    "the agent's writes were paused {count} times by the privacy check in the last minute": {
        'en': "the agent's writes were paused {count} times by the privacy check in the last minute",
        'de': 'die Schreibzugriffe des Agenten wurden in der letzten Minute {count}-mal von der Datenschutzprüfung angehalten'},
    'Allow the name once': {
        'en': 'Allow the name once',
        'de': 'Namen einmal erlauben'},
    'Allow the name for this run': {
        'en': 'Allow the name for this run',
        'de': 'Namen für diesen Lauf erlauben'},
    'Every address that proves to be the name passes until this sandbox stops; a resumed session asks once whether to release it again': {
        'en': 'Every address that proves to be the name passes until this sandbox stops; a resumed session asks once whether to release it again',
        'de': 'Jede Adresse, die sich als der Name erweist, geht durch, bis diese Sandbox stoppt; eine fortgesetzte Sitzung fragt einmal, ob er wieder freigegeben wird'},
    'Allow the name always': {
        'en': 'Allow the name always',
        'de': 'Namen immer erlauben'},
    'Allow the name': {
        'en': 'Allow the name',
        'de': 'Namen erlauben'},
    'its certificate, checked on this connection': {
        'en': 'its certificate, checked on this connection',
        'de': 'sein Zertifikat, auf dieser Verbindung geprüft'},
    "this host's resolver, asked when you answer": {
        'en': "this host's resolver, asked when you answer",
        'de': 'der Resolver dieses Hosts, gefragt, wenn Sie antworten'},
    '{name} at every address that proves to be it ({proof})': {
        'en': '{name} at every address that proves to be it ({proof})',
        'de': '{name} an jeder Adresse, die sich als dieser Name erweist ({proof})'},
    'passed by name': {
        'en': 'passed by name',
        'de': 'durch Namen durchgelassen'},
    'not released by you: its released name proved itself there': {
        'en': 'not released by you: its released name proved itself there',
        'de': 'nicht von Ihnen freigegeben: sein freigegebener Name hat sich dort bewiesen'},
    '{count} passed by name': {
        'en': '{count} passed by name',
        'de': '{count} durch Namen durchgelassen'},
    'follow the name to all its addresses (the default)': {
        'en': 'follow the name to all its addresses (the default)',
        'de': 'dem Namen zu allen seinen Adressen folgen (Standard)'},
    'pass once the name is proven': {
        'en': 'pass once the name is proven',
        'de': 'durchlassen, sobald der Name bewiesen ist'},
    'ask about each address': {
        'en': 'ask about each address',
        'de': 'bei jeder Adresse fragen'},
    'Addresses of released names': {
        'en': 'Addresses of released names',
        'de': 'Adressen freigegebener Namen'},
    "A name often has several addresses, and a CDN's change. Follow: a name you allowed opens every address it points to (at the start, in the sandbox's DNS answers, in this host's lookups) on the ports you allowed it for; a private one only for a name you gave yourself, never loopback or a metadata service. Proven: an address nobody released passes for a released name once its certificate (or, unopened, this host's resolver) proves the name, never a private one. Ask: each such address is a question (address_by_name in {path}; --address-by-name wins).": {
        'en': "A name often has several addresses, and a CDN's change. Follow: a name you allowed opens every address it points to (at the start, in the sandbox's DNS answers, in this host's lookups) on the ports you allowed it for; a private one only for a name you gave yourself, never loopback or a metadata service. Proven: an address nobody released passes for a released name once its certificate (or, unopened, this host's resolver) proves the name, never a private one. Ask: each such address is a question (address_by_name in {path}; --address-by-name wins).",
        'de': 'Ein Name hat oft mehrere Adressen, und die eines CDN wechseln. Folgen: Ein Name, den Sie freigaben, öffnet jede Adresse, auf die er zeigt (beim Start, in den DNS-Antworten der Sandbox, in den Abfragen dieses Hosts), auf den Ports, für die Sie ihn freigaben; eine private nur für einen Namen, den Sie selbst angaben, nie Loopback oder einen Metadaten-Dienst. Bewiesen: Eine Adresse, die niemand freigab, geht für einen freigegebenen Namen durch, sobald ihr Zertifikat (ungeöffnet: der Resolver dieses Hosts) den Namen beweist, nie eine private. Fragen: Jede solche Adresse ist eine Rückfrage (address_by_name in {path}; --address-by-name geht vor).'},
    '(Allow the name: every address that proves to be {host})': {
        'en': '(Allow the name: every address that proves to be {host})',
        'de': '(Namen erlauben: jede Adresse, die sich als {host} erweist)'},
    "Apply this board's limits to {run} now": {
        'en': "Apply this board's limits to {run} now",
        'de': 'Die Grenzen dieses Boards jetzt auf {run} anwenden'},
    'Set a limit on the part first.': {
        'en': 'Set a limit on the part first.',
        'de': 'Zuerst eine Grenze am Teil setzen.'},
    'Apply now': {
        'en': 'Apply now',
        'de': 'Jetzt anwenden'},
    "Restart {run}'s instance of {name} with {limits} now? The agent keeps running; a call it has open ends with an error that says so. Other starts keep theirs.": {
        'en': "Restart {run}'s instance of {name} with {limits} now? The agent keeps running; a call it has open ends with an error that says so. Other starts keep theirs.",
        'de': 'Die Instanz von {name} für {run} jetzt mit {limits} neu starten? Der Agent läuft weiter; ein offener Aufruf endet mit einem Fehler, der es sagt. Andere Starts behalten ihre.'},
    "Only {run}'s instance of the server restarts with them (sandbox-ai mcp change): the agent keeps running, a call it has open ends with an error that says so": {
        'en': "Only {run}'s instance of the server restarts with them (sandbox-ai mcp change): the agent keeps running, a call it has open ends with an error that says so",
        'de': 'Nur die Instanz des Servers für {run} startet damit neu (sandbox-ai mcp change): Der Agent läuft weiter, ein offener Aufruf endet mit einem Fehler, der es sagt'},
    '{name} needs a restart for {what}: restart it now with {what}? Its state is kept; the agent continues.': {
        'en': '{name} needs a restart for {what}: restart it now with {what}? Its state is kept; the agent continues.',
        'de': '{name} braucht für {what} einen Neustart: jetzt mit {what} neu starten? Sein Zustand bleibt erhalten; der Agent macht weiter.'},
    'its options as they are now': {
        'en': 'its options as they are now',
        'de': 'seine Optionen, wie sie jetzt sind'},
    'Remove now: {what}': {
        'en': 'Remove now: {what}',
        'de': 'Jetzt entfernen: {what}'},
    'Restart {start} with them…': {
        'en': 'Restart {start} with them…',
        'de': '{start} damit neu starten…'},
    'The Sessions page is not there: open it once, then Add now.': {
        'en': 'The Sessions page is not there: open it once, then Add now.',
        'de': 'Die Seite Sitzungen ist nicht da: einmal öffnen, dann Jetzt hinzufügen.'},
    '{start} is not listed on the Sessions page (yet): read it again there, then Add now.': {
        'en': '{start} is not listed on the Sessions page (yet): read it again there, then Add now.',
        'de': '{start} steht (noch) nicht auf der Seite Sitzungen: dort neu einlesen, dann Jetzt hinzufügen.'},
    'The Sessions page is not there: open it once, then Remove now.': {
        'en': 'The Sessions page is not there: open it once, then Remove now.',
        'de': 'Die Seite Sitzungen ist nicht da: einmal öffnen, dann Jetzt entfernen.'},
    "{start} runs this project now: {live} of the Board's values are in its sandbox, {options} only in the options, {restart} wait for a restart.": {
        'en': "{start} runs this project now: {live} of the Board's values are in its sandbox, {options} only in the options, {restart} wait for a restart.",
        'de': '{start} führt dieses Projekt jetzt aus: {live} der Werte des Boards sind in seiner Sandbox, {options} nur in den Optionen, {restart} warten auf einen Neustart.'},
    'Add now: {what}': {
        'en': 'Add now: {what}',
        'de': 'Jetzt hinzufügen: {what}'},
    '● {what}: in {start} now, not on the Board': {
        'en': '● {what}: in {start} now, not on the Board',
        'de': '● {what}: jetzt in {start}, nicht auf dem Board'},
    'One restart gives it everything that waits for one: {what}': {
        'en': 'One restart gives it everything that waits for one: {what}',
        'de': 'Ein Neustart gibt ihm alles, was auf einen wartet: {what}'},
    '{start} runs this project now:': {
        'en': '{start} runs this project now:',
        'de': '{start} führt dieses Projekt jetzt aus:'},
    'Give it to {start} now, asked first as the Sessions page asks; the Board stays as it is': {
        'en': 'Give it to {start} now, asked first as the Sessions page asks; the Board stays as it is',
        'de': 'Jetzt an {start} geben, zuerst gefragt wie auf der Seite Sitzungen; das Board bleibt, wie es ist'},
    'Now: sandbox-ai {command} {start}': {
        'en': 'Now: sandbox-ai {command} {start}',
        'de': 'Jetzt: sandbox-ai {command} {start}'},
    "{name} is not offered for {run}: it is attached already, or neither its host's store nor the signed catalog has it.": {
        'en': "{name} is not offered for {run}: it is attached already, or neither its host's store nor the signed catalog has it.",
        'de': '{name} wird für {run} nicht angeboten: Es ist schon eingebunden, oder weder der Speicher seines Hosts noch der signierte Katalog hat es.'},
    'sandbox-ai there does not take {options}.': {
        'en': 'sandbox-ai there does not take {options}.',
        'de': 'sandbox-ai dort nimmt {options} nicht an.'},
    '● {what}: in {start} now': {
        'en': '● {what}: in {start} now',
        'de': '● {what}: jetzt in {start}'},
    '○ {what}: only in the options, not in {start}': {
        'en': '○ {what}: only in the options, not in {start}',
        'de': '○ {what}: nur in den Optionen, nicht in {start}'},
    '◌ {what}: waits for a restart of {start} ({why})': {
        'en': '◌ {what}: waits for a restart of {start} ({why})',
        'de': '◌ {what}: wartet auf einen Neustart von {start} ({why})'},
    "Only a restart gives a running sandbox a publish login (its tools' variables and the questions before every upload are set when it starts): Give to a running sandbox… asks which session, then restarts it with --publish KIND - its state is kept, the agent continues.": {
        'en': "Only a restart gives a running sandbox a publish login (its tools' variables and the questions before every upload are set when it starts): Give to a running sandbox… asks which session, then restarts it with --publish KIND - its state is kept, the agent continues.",
        'de': 'Nur ein Neustart gibt einer laufenden Sandbox ein Veröffentlichungs-Login (die Variablen ihrer Werkzeuge und die Fragen vor jedem Upload werden beim Start gesetzt): An laufende Sandbox übergeben… fragt, welche Sitzung, und startet sie dann mit --publish KIND neu - ihr Zustand bleibt erhalten, der Agent macht weiter.'},
    'Only a restart gives a running sandbox an identity (commits before and after would carry different names): Give to a running sandbox… asks which session, then restarts it with --identity NAME - its state is kept, the agent continues.': {
        'en': 'Only a restart gives a running sandbox an identity (commits before and after would carry different names): Give to a running sandbox… asks which session, then restarts it with --identity NAME - its state is kept, the agent continues.',
        'de': 'Nur ein Neustart gibt einer laufenden Sandbox eine Identität (Commits davor und danach trügen verschiedene Namen): An laufende Sandbox übergeben… fragt, welche Sitzung, und startet sie dann mit --identity NAME neu - ihr Zustand bleibt erhalten, der Agent macht weiter.'},
    'Only a restart gives a running sandbox a VPN or Tor (connections made before the tunnel would have left outside it): Give to a running sandbox… asks which session, then restarts it with --vpn PROFILE - its state is kept, the agent continues.': {
        'en': 'Only a restart gives a running sandbox a VPN or Tor (connections made before the tunnel would have left outside it): Give to a running sandbox… asks which session, then restarts it with --vpn PROFILE - its state is kept, the agent continues.',
        'de': 'Nur ein Neustart gibt einer laufenden Sandbox ein VPN oder Tor (Verbindungen von vor dem Tunnel wären außerhalb davon gegangen): An laufende Sandbox übergeben… fragt, welche Sitzung, und startet sie dann mit --vpn PROFILE neu - ihr Zustand bleibt erhalten, der Agent macht weiter.'},
    'Choose one in the list first.': {
        'en': 'Choose one in the list first.',
        'de': 'Zuerst einen Eintrag in der Liste wählen.'},
    'No session runs there now: a running session is restarted with it (a sandbox without a kept start keeps nothing to restart).': {
        'en': 'No session runs there now: a running session is restarted with it (a sandbox without a kept start keeps nothing to restart).',
        'de': 'Dort läuft jetzt keine Sitzung: Eine laufende Sitzung wird damit neu gestartet (eine Sandbox ohne aufbewahrten Start hat nichts zum Neustarten).'},
    'Which running session gets {value}?': {
        'en': 'Which running session gets {value}?',
        'de': 'Welche laufende Sitzung bekommt {value}?'},
    'Restart with…': {
        'en': 'Restart with…',
        'de': 'Mit neu starten…'},
    'What only a restart gives it - a display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger /tmp, nested containers, an identity, publish logins: asked once, with why; its state is kept': {
        'en': 'What only a restart gives it - a display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger /tmp, nested containers, an identity, publish logins: asked once, with why; its state is kept',
        'de': 'Was nur ein Neustart ihr gibt - ein Bildschirm, Ton, eine GPU, ein VPN oder Tor, Cairn, ARTEX, ein größeres /tmp, Container in der Sandbox, eine Identität, Veröffentlichungs-Logins: einmal gefragt, mit dem Grund; ihr Zustand bleibt erhalten'},
    "the agent's display is fixed at its start": {
        'en': "the agent's display is fixed at its start",
        'de': 'der Bildschirm des Agenten steht bei seinem Start fest'},
    "it opens your desktop's compositor to the sandbox (security)": {
        'en': "it opens your desktop's compositor to the sandbox (security)",
        'de': 'es öffnet den Compositor Ihres Desktops für die Sandbox (Sicherheit)'},
    'sound needs another image': {
        'en': 'sound needs another image',
        'de': 'Ton braucht ein anderes Image'},
    "a GPU's driver libraries are set when the container is made": {
        'en': "a GPU's driver libraries are set when the container is made",
        'de': 'die Treiberbibliotheken einer GPU werden gesetzt, wenn der Container entsteht'},
    'connections made before the tunnel would have left outside it (security)': {
        'en': 'connections made before the tunnel would have left outside it (security)',
        'de': 'Verbindungen von vor dem Tunnel wären außerhalb davon gegangen (Sicherheit)'},
    'it is a way past the tunnel (security)': {
        'en': 'it is a way past the tunnel (security)',
        'de': 'es ist ein Weg am Tunnel vorbei (Sicherheit)'},
    "Cairn's workers get their setup at their start": {
        'en': "Cairn's workers get their setup at their start",
        'de': 'Cairns Arbeiter bekommen ihre Einrichtung bei ihrem Start'},
    "ARTEX's console is forwarded by the start's launcher": {
        'en': "ARTEX's console is forwarded by the start's launcher",
        'de': 'die Konsole von ARTEX leitet der Launcher des Starts weiter'},
    'a larger /tmp is not certain in every mount namespace the agent sees': {
        'en': 'a larger /tmp is not certain in every mount namespace the agent sees',
        'de': 'ein größeres /tmp ist nicht in jedem Mount-Namespace sicher, den der Agent sieht'},
    'user namespaces and a seccomp filter are set before the agent (security)': {
        'en': 'user namespaces and a seccomp filter are set before the agent (security)',
        'de': 'User-Namespaces und ein Seccomp-Filter werden vor dem Agenten gesetzt (Sicherheit)'},
    'commits before and after would carry different names': {
        'en': 'commits before and after would carry different names',
        'de': 'Commits davor und danach trügen verschiedene Namen'},
    "the agent's environment is fixed at its start": {
        'en': "the agent's environment is fixed at its start",
        'de': 'die Umgebung des Agenten steht bei seinem Start fest'},
    "the proxy's registry logins are set at its start": {
        'en': "the proxy's registry logins are set at its start",
        'de': 'die Registry-Logins des Proxys werden bei seinem Start gesetzt'},
    "it takes a host out of the proxy's rules and checks (security)": {
        'en': "it takes a host out of the proxy's rules and checks (security)",
        'de': 'es nimmt einen Host aus den Regeln und Prüfungen des Proxys (Sicherheit)'},
    "it takes every connection out of the proxy's rules and checks (security)": {
        'en': "it takes every connection out of the proxy's rules and checks (security)",
        'de': 'es nimmt jede Verbindung aus den Regeln und Prüfungen des Proxys (Sicherheit)'},
    "a folder at a path of your choice needs the agent's mounts at its start (workspace add: /workspaces)": {
        'en': "a folder at a path of your choice needs the agent's mounts at its start (workspace add: /workspaces)",
        'de': 'ein Ordner an einem Pfad Ihrer Wahl braucht die Mounts des Agenten bei seinem Start (workspace add: /workspaces)'},
    'the link to a service is made when the run starts': {
        'en': 'the link to a service is made when the run starts',
        'de': 'die Verbindung zu einem Dienst entsteht beim Start des Laufs'},
    'A display for GUI programs (--gui)': {
        'en': 'A display for GUI programs (--gui)',
        'de': 'Ein Bildschirm für GUI-Programme (--gui)'},
    'Sound inside the sandbox (--audio virtual)': {
        'en': 'Sound inside the sandbox (--audio virtual)',
        'de': 'Ton in der Sandbox (--audio virtual)'},
    'A GPU (--gpu nvidia or rocm)…': {
        'en': 'A GPU (--gpu nvidia or rocm)…',
        'de': 'Eine GPU (--gpu nvidia oder rocm)…'},
    'A VPN or Tor profile in front (--vpn)…': {
        'en': 'A VPN or Tor profile in front (--vpn)…',
        'de': 'Ein VPN- oder Tor-Profil davor (--vpn)…'},
    "Cairn's board (--cairn)": {
        'en': "Cairn's board (--cairn)",
        'de': 'Cairns Board (--cairn)'},
    'ARTEX (--artex)': {
        'en': 'ARTEX (--artex)',
        'de': 'ARTEX (--artex)'},
    'A larger /tmp (--tmp-size)…': {
        'en': 'A larger /tmp (--tmp-size)…',
        'de': 'Ein größeres /tmp (--tmp-size)…'},
    'Containers inside the sandbox (--nested-containers)': {
        'en': 'Containers inside the sandbox (--nested-containers)',
        'de': 'Container in der Sandbox (--nested-containers)'},
    'An identity (--identity)…': {
        'en': 'An identity (--identity)…',
        'de': 'Eine Identität (--identity)…'},
    'Publish logins (--publish)…': {
        'en': 'Publish logins (--publish)…',
        'de': 'Veröffentlichungs-Logins (--publish)…'},
    'Which GPU?': {
        'en': 'Which GPU?',
        'de': 'Welche GPU?'},
    'Which VPN or Tor profile (sandbox-ai vpn list)?': {
        'en': 'Which VPN or Tor profile (sandbox-ai vpn list)?',
        'de': 'Welches VPN- oder Tor-Profil (sandbox-ai vpn list)?'},
    'How large (e.g. 8g)?': {
        'en': 'How large (e.g. 8g)?',
        'de': 'Wie groß (z. B. 8g)?'},
    'Which identity (sandbox-ai identities)?': {
        'en': 'Which identity (sandbox-ai identities)?',
        'de': 'Welche Identität (sandbox-ai identities)?'},
    'Which kinds (e.g. npm,pypi)?': {
        'en': 'Which kinds (e.g. npm,pypi)?',
        'de': 'Welche Arten (z. B. npm,pypi)?'},
    '{name} gets these only with a restart (its state is kept; the agent continues). Which one?': {
        'en': '{name} gets these only with a restart (its state is kept; the agent continues). Which one?',
        'de': '{name} bekommt diese nur mit einem Neustart (sein Zustand bleibt erhalten; der Agent macht weiter). Welches?'},
    'What only a restart gives the selected running session - a display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger /tmp, nested containers, an identity, publish logins: asked once, with why (sandbox-ai resume NAME --restart OPTION); its state is kept, the agent continues': {
        'en': 'What only a restart gives the selected running session - a display, sound, a GPU, a VPN or Tor, Cairn, ARTEX, a larger /tmp, nested containers, an identity, publish logins: asked once, with why (sandbox-ai resume NAME --restart OPTION); its state is kept, the agent continues',
        'de': 'Was nur ein Neustart der gewählten laufenden Sitzung gibt - ein Bildschirm, Ton, eine GPU, ein VPN oder Tor, Cairn, ARTEX, ein größeres /tmp, Container in der Sandbox, eine Identität, Veröffentlichungs-Logins: einmal gefragt, mit dem Grund (sandbox-ai resume NAME --restart OPTION); ihr Zustand bleibt erhalten, der Agent macht weiter'},
    'Take {name} from the new shells of {start}? A shell that has it keeps it until it ends.': {
        'en': 'Take {name} from the new shells of {start}? A shell that has it keeps it until it ends.',
        'de': '{name} den neuen Shells von {start} wegnehmen? Eine Shell, die es hat, behält es, bis sie endet.'},
    "Give the real value of the secret {secret} to {run} as the variable {name}, until it ends? It enters the sandbox as with --secret-env at a start: the agent can read it. New shells get it (every bash -c, a login shell); the running agent's own environment cannot change. Its logs redact the value.": {
        'en': "Give the real value of the secret {secret} to {run} as the variable {name}, until it ends? It enters the sandbox as with --secret-env at a start: the agent can read it. New shells get it (every bash -c, a login shell); the running agent's own environment cannot change. Its logs redact the value.",
        'de': 'Den echten Wert des Geheimnisses {secret} an {run} als Variable {name} übergeben, bis es endet? Er kommt in die Sandbox wie mit --secret-env bei einem Start: Der Agent kann ihn lesen. Neue Shells bekommen ihn (jedes bash -c, eine Login-Shell); die eigene Umgebung des laufenden Agenten kann sich nicht ändern. Seine Protokolle schwärzen den Wert.'},
    'Giving the variable…': {
        'en': 'Giving the variable…',
        'de': 'Die Variable wird übergeben…'},
    'Give the variable': {
        'en': 'Give the variable',
        'de': 'Die Variable übergeben'},
    "{run} has the variable {name} for new shells now (the value is not shown); the running agent's own environment cannot change. To take it back from new shells: sandbox-ai secrets revoke {id} {name}": {
        'en': "{run} has the variable {name} for new shells now (the value is not shown); the running agent's own environment cannot change. To take it back from new shells: sandbox-ai secrets revoke {id} {name}",
        'de': '{run} hat die Variable {name} jetzt für neue Shells (der Wert wird nicht gezeigt); die eigene Umgebung des laufenden Agenten kann sich nicht ändern. Um sie den neuen Shells wieder wegzunehmen: sandbox-ai secrets revoke {id} {name}'},
    'As a variable with its real value, for new shells (--secret-env)': {
        'en': 'As a variable with its real value, for new shells (--secret-env)',
        'de': 'Als Variable mit dem echten Wert, für neue Shells (--secret-env)'},
    "The value enters the sandbox as with --secret-env at a start: the agent can read it. New shells get it (every bash -c, a login shell); the running agent's own environment cannot change. Its logs redact the value.": {
        'en': "The value enters the sandbox as with --secret-env at a start: the agent can read it. New shells get it (every bash -c, a login shell); the running agent's own environment cannot change. Its logs redact the value.",
        'de': 'Der Wert kommt in die Sandbox wie mit --secret-env bei einem Start: Der Agent kann ihn lesen. Neue Shells bekommen ihn (jedes bash -c, eine Login-Shell); die eigene Umgebung des laufenden Agenten kann sich nicht ändern. Seine Protokolle schwärzen den Wert.'},
    # answers say what they hold (2026-11-27)
    'A name opens HTTPS (port 443) of its addresses; another port asks again.': {
        'en': 'A name opens HTTPS (port 443) of its addresses; another port asks again.',
        'de': 'Ein Name öffnet HTTPS (Port 443) seiner Adressen; ein anderer Port fragt erneut.'},
    '({name} is released for HTTPS (port 443) only: this port asks)': {
        'en': '({name} is released for HTTPS (port 443) only: this port asks)',
        'de': '({name} ist nur für HTTPS (Port 443) freigegeben: dieser Port fragt)'},
    # a SYN gate question names what the run's own DNS answered for its address (2026-12-14)
    "(from this run's DNS: {names}; a hint, not a proof)": {
        'en': "(from this run's DNS: {names}; a hint, not a proof)",
        'de': '(aus dem DNS dieses Laufs: {names}; ein Hinweis, kein Beweis)'},
    '{names} and {count} more': {
        'en': '{names} and {count} more',
        'de': '{names} und {count} weitere'},
    # a resume offers what its last run released (2026-11-27)
    'Release again for this run?': {
        'en': 'Release again for this run?',
        'de': 'Für diesen Lauf wieder freigeben?'},
    'What their last run released for the run, not saved at the stop. Released again, it holds for this run alone; an address may belong to someone else by now.': {
        'en': 'What their last run released for the run, not saved at the stop. Released again, it holds for this run alone; an address may belong to someone else by now.',
        'de': 'Was ihr letzter Lauf für den Lauf freigegeben hat, beim Stoppen nicht gespeichert. Wieder freigegeben, gilt es nur für diesen Lauf; eine Adresse kann inzwischen jemand anderem gehören.'},
    'Not offered: {what}: {why}': {
        'en': 'Not offered: {what}: {why}',
        'de': 'Nicht angeboten: {what}: {why}'},
    'Resume and release the ticked again': {
        'en': 'Resume and release the ticked again',
        'de': 'Fortsetzen und die angehakten wieder freigeben'},
    'Resume without them': {
        'en': 'Resume without them',
        'de': 'Ohne sie fortsetzen'},
    'Restart and release the ticked again': {
        'en': 'Restart and release the ticked again',
        'de': 'Neu starten und die angehakten wieder freigeben'},
    'Restart without them': {
        'en': 'Restart without them',
        'de': 'Ohne sie neu starten'},
    'They are forgotten: a later resume does not offer them': {
        'en': 'They are forgotten: a later resume does not offer them',
        'de': 'Sie werden vergessen: ein späteres Fortsetzen bietet sie nicht an'},
    # == The ways out of a launcher's refusal under the Board (its fixes: board_view.WAY_LABELS) ==
    'Start without real DNS': {
        'en': 'Start without real DNS',
        'de': 'Ohne echtes DNS starten'},
    'Open names their connection proves': {
        'en': 'Open names their connection proves',
        'de': 'Namen öffnen, die ihre Verbindung beweist'},
    'Release the hosts one by one…': {
        'en': 'Release the hosts one by one…',
        'de': 'Die Hosts einzeln freigeben…'},
    "Takes --dns and --nameserver off the Network part: names below the domain are then opened as the sandbox's own resolver answers them": {
        'en': "Takes --dns and --nameserver off the Network part: names below the domain are then opened as the sandbox's own resolver answers them",
        'de': 'Nimmt --dns und --nameserver vom Baustein Netzwerk: Namen unterhalb der Domain werden dann geöffnet, wenn der eigene Resolver der Sandbox sie beantwortet'},
    "Sets address by name to verified (Connection proxy part): an address nobody released opens for a name below the domain when the connection proves that name - its certificate, or this host's own lookup": {
        'en': "Sets address by name to verified (Connection proxy part): an address nobody released opens for a name below the domain when the connection proves that name - its certificate, or this host's own lookup",
        'de': 'Setzt Adressen freigegebener Namen auf bewiesen (Baustein Verbindungs-Proxy): Eine Adresse, die niemand freigab, öffnet sich für einen Namen unterhalb der Domain, wenn die Verbindung diesen Namen beweist - sein Zertifikat oder die eigene Auflösung dieses Hosts'},
    "Shows the Network part's host field: name each host you need (api.example.com) instead of the whole domain": {
        'en': "Shows the Network part's host field: name each host you need (api.example.com) instead of the whole domain",
        'de': 'Zeigt das Host-Feld des Bausteins Netzwerk: Nennen Sie jeden Host, den Sie brauchen (api.example.com), statt der ganzen Domain'},
    'About: {parts}': {
        'en': 'About: {parts}',
        'de': 'Betrifft: {parts}'},
    '{part} ({options})': {
        'en': '{part} ({options})',
        'de': '{part} ({options})'},
    'Change the board': {
        'en': 'Change the board',
        'de': 'Board ändern'},
    'The board could not be changed so; change it yourself: {how}': {
        'en': 'The board could not be changed so; change it yourself: {how}',
        'de': 'Das Board ließ sich so nicht ändern; ändern Sie es selbst: {how}'},
    'The question changed just before the click: nothing was answered. Click again to answer it.': {
        'en': 'The question changed just before the click: nothing was answered. Click again to answer it.',
        'de': 'Die Frage hat sich kurz vor dem Klick geändert: Es wurde nichts beantwortet. Klicken Sie noch einmal, um sie zu beantworten.'},
    'Restart it now with {agent}? The agent continues its conversation.': {
        'en': 'Restart it now with {agent}? The agent continues its conversation.',
        'de': 'Jetzt mit {agent} neu starten? Der Agent setzt sein Gespräch fort.'},
    '{agent} cannot help this session now: {why}': {
        'en': '{agent} cannot help this session now: {why}',
        'de': '{agent} kann dieser Sitzung jetzt nicht helfen: {why}'},
    '({name} again, at an address that did not prove to be it: the name is released)': {
        'en': '({name} again, at an address that did not prove to be it: the name is released)',
        'de': '({name} schon wieder, unter einer Adresse, die sich nicht als dieser Name erwies: Der Name ist freigegeben)'},
    '({name} again, at another address: release the name to end these questions)': {
        'en': '({name} again, at another address: release the name to end these questions)',
        'de': '({name} schon wieder, unter einer anderen Adresse: Geben Sie den Namen frei, dann enden diese Rückfragen)'},
    '(the {nth} question for this name)': {
        'en': '(the {nth} question for this name)',
        'de': '(die {nth} Rückfrage zu diesem Namen)'},
    'Offered on a question only.': {
        'en': 'Offered on a question only.',
        'de': 'Nur bei einer Rückfrage angeboten.'},
    'Answered already: nothing waits for it. Release the name for this run or always.': {
        'en': 'Answered already: nothing waits for it. Release the name for this run or always.',
        'de': 'Schon beantwortet: Nichts wartet darauf. Geben Sie den Namen für diesen Lauf oder immer frei.'},
    'Only the agent names it for this connection: released for this run or always, never once.': {
        'en': 'Only the agent names it for this connection: released for this run or always, never once.',
        'de': 'Nur der Agent nennt ihn für diese Verbindung: freigegeben für diesen Lauf oder immer, nie einmal.'},
    'The connection names no host name: only its address can be released (Allow, or Add a release…).': {
        'en': 'The connection names no host name: only its address can be released (Allow, or Add a release…).',
        'de': 'Die Verbindung nennt keinen Hostnamen: Nur ihre Adresse kann freigegeben werden (Erlauben oder Freigabe hinzufügen…).'},
    "Only the agent names {name} for this connection. Releasing it opens HTTPS (port 443) of the addresses this computer's resolver gives it; this and every later connection passes only where it proves the name (its certificate or this computer's resolver).": {
        'en': "Only the agent names {name} for this connection. Releasing it opens HTTPS (port 443) of the addresses this computer's resolver gives it; this and every later connection passes only where it proves the name (its certificate or this computer's resolver).",
        'de': 'Nur der Agent nennt {name} für diese Verbindung. Die Freigabe öffnet HTTPS (Port 443) der Adressen, die die Namensauflösung dieses Rechners ihm gibt; diese und jede spätere Verbindung kommt nur durch, wo sie den Namen beweist (ihr Zertifikat oder die Namensauflösung dieses Rechners).'},
    'Once (this connection)': {
        'en': 'Once (this connection)',
        'de': 'Einmal (diese Verbindung)'},
    'For this run': {
        'en': 'For this run',
        'de': 'Für diesen Lauf'},
    'Always': {
        'en': 'Always',
        'de': 'Immer'},
    'Released from its question: this refusal names none that is still listed.': {
        'en': 'Released from its question: this refusal names none that is still listed.',
        'de': 'Wird aus ihrer Rückfrage freigegeben: Diese Ablehnung nennt keine, die noch gelistet ist.'},
    'All addresses of the name': {
        'en': 'All addresses of the name',
        'de': 'Alle Adressen des Namens'},
    'The domain and every name below it': {
        'en': 'The domain and every name below it',
        'de': 'Die Domain und jeder Name darunter'},
    'All addresses of {name}': {
        'en': 'All addresses of {name}',
        'de': 'Alle Adressen von {name}'},
    'No domain to release: {name} lies at or below a public suffix, where anyone can have a name.': {
        'en': 'No domain to release: {name} lies at or below a public suffix, where anyone can have a name.',
        'de': 'Keine Domain freizugeben: {name} liegt auf oder unter einer öffentlichen Endung, unter der jeder einen Namen haben kann.'},
    'Every name below {domain}, as its connection proves it (HTTPS, port 443); asked first.': {
        'en': 'Every name below {domain}, as its connection proves it (HTTPS, port 443); asked first.',
        'de': 'Jeder Name unter {domain}, sobald seine Verbindung ihn beweist (HTTPS, Port 443); vorher gefragt.'},
    '{domain} lies below {suffix}, a shared service where anyone can rent a name.': {
        'en': '{domain} lies below {suffix}, a shared service where anyone can rent a name.',
        'de': '{domain} liegt unter {suffix}, einem geteilten Dienst, bei dem jeder einen Namen mieten kann.'},
    'The domain {domain} and every name below it': {
        'en': 'The domain {domain} and every name below it',
        'de': 'Die Domain {domain} und jeder Name darunter'},
    'Add a release…': {
        'en': 'Add a release…',
        'de': 'Freigabe hinzufügen…'},
    "The Allow… dialog for this question's run, filled in with what it asks for: another port, a network, a port on this computer, DNS": {
        'en': "The Allow… dialog for this question's run, filled in with what it asks for: another port, a network, a port on this computer, DNS",
        'de': 'Der Dialog Erlauben… für den Lauf dieser Rückfrage, ausgefüllt mit dem, worum sie bittet: ein anderer Port, ein Netz, ein Port dieses Rechners, DNS'},
    'Release more': {
        'en': 'Release more',
        'de': 'Mehr freigeben'},
    'A domain is released for this run or always.': {
        'en': 'A domain is released for this run or always.',
        'de': 'Eine Domain wird für diesen Lauf oder immer freigegeben.'},
    'Release {domain} for {run}': {
        'en': 'Release {domain} for {run}',
        'de': '{domain} für {run} freigeben'},
    'Release {domain} and every name below it for {run}? Every name below {domain} is reached, as its connection proves it (HTTPS, port 443); other ports and plain HTTP still ask.': {
        'en': 'Release {domain} and every name below it for {run}? Every name below {domain} is reached, as its connection proves it (HTTPS, port 443); other ports and plain HTTP still ask.',
        'de': '{domain} und jeden Namen darunter für {run} freigeben? Jeder Name unter {domain} wird erreicht, sobald seine Verbindung ihn beweist (HTTPS, Port 443); andere Ports und einfaches HTTP fragen weiter.'},
    "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-domain {domain}). Revoke (Inspection › Allowed now) takes it back for this run, Forget… (Inspection › Remembered) for later starts.": {
        'en': "Also for its later starts: written into the project's trusted .sandbox-ai.json (--allow-domain {domain}). Revoke (Inspection › Allowed now) takes it back for this run, Forget… (Inspection › Remembered) for later starts.",
        'de': 'Auch für seine späteren Starts: in die vertraute .sandbox-ai.json des Projekts geschrieben (--allow-domain {domain}). Zurücknehmen (Inspektion › Jetzt erlaubt) nimmt es für diesen Lauf zurück, Vergessen… (Inspektion › Gemerkt) für spätere Starts.'},
    '{domain} lies below {suffix}, a shared service where anyone can rent a name: the agent could open any server anyone rents below {suffix}, and send data there.\n\nRelease it anyway?': {
        'en': '{domain} lies below {suffix}, a shared service where anyone can rent a name: the agent could open any server anyone rents below {suffix}, and send data there.\n\nRelease it anyway?',
        'de': '{domain} liegt unter {suffix}, einem geteilten Dienst, bei dem jeder einen Namen mieten kann: Der Agent könnte jeden Server öffnen, den jemand unter {suffix} mietet, und Daten dorthin senden.\n\nTrotzdem freigeben?'},
    'Release anyway': {
        'en': 'Release anyway',
        'de': 'Trotzdem freigeben'},
    'Not released: {why}': {
        'en': 'Not released: {why}',
        'de': 'Nicht freigegeben: {why}'},
    'Not released': {
        'en': 'Not released',
        'de': 'Nicht freigegeben'},
    'Released: {what}': {
        'en': 'Released: {what}',
        'de': 'Freigegeben: {what}'},
    'Its connection went on.': {
        'en': 'Its connection went on.',
        'de': 'Ihre Verbindung ging weiter.'},
    'The question stays open where nothing proves the name for this connection.': {
        'en': 'The question stays open where nothing proves the name for this connection.',
        'de': 'Die Rückfrage bleibt offen, wo nichts den Namen für diese Verbindung beweist.'},
    'Offered for a connection: this question asks for something else.': {
        'en': 'Offered for a connection: this question asks for something else.',
        'de': 'Für eine Verbindung angeboten: Diese Rückfrage bittet um etwas anderes.'},
    'HTTPS (port 443), released from a question': {
        'en': 'HTTPS (port 443), released from a question',
        'de': 'HTTPS (Port 443), aus einer Rückfrage freigegeben'},
    '{domain} and below, released from a question': {
        'en': '{domain} and below, released from a question',
        'de': '{domain} und darunter, aus einer Rückfrage freigegeben'},
    'allowed: a domain and every name below it (project file)': {
        'en': 'allowed: a domain and every name below it (project file)',
        'de': 'erlaubt: eine Domain und jeder Name darunter (Projektdatei)'},
    # == the active board and what runs for a session (2026-11-28) ==
    'Runs: {parts}': {
        'en': 'Runs: {parts}',
        'de': 'Läuft: {parts}'},
    'This is the active board of {name}: Save writes what it runs with into the project file of {folder} - the saved board is replaced.': {
        'en': 'This is the active board of {name}: Save writes what it runs with into the project file of {folder} - the saved board is replaced.',
        'de': 'Dies ist das aktive Board von {name}: Speichern schreibt, womit es läuft, in die Projektdatei von {folder} - das gespeicherte Board wird ersetzt.'},
    'Show the saved board': {
        'en': 'Show the saved board',
        'de': 'Gespeichertes Board zeigen'},
    'Show the active board': {
        'en': 'Show the active board',
        'de': 'Aktives Board zeigen'},
    'Reading what {name} runs with now…': {
        'en': 'Reading what {name} runs with now…',
        'de': 'Lese, womit {name} jetzt läuft…'},
    '{name} ended: this board shows what it ran with.': {
        'en': '{name} ended: this board shows what it ran with.',
        'de': '{name} ist beendet: Dieses Board zeigt, womit es lief.'},
    'The saved board of {folder}: {name} runs with its active board.': {
        'en': 'The saved board of {folder}: {name} runs with its active board.',
        'de': 'Das gespeicherte Board von {folder}: {name} läuft mit seinem aktiven Board.'},
    "The project's own board, as it was saved or left; the session runs on as it is": {
        'en': "The project's own board, as it was saved or left; the session runs on as it is",
        'de': 'Das eigene Board des Projekts, wie es gespeichert oder verlassen wurde; die Sitzung läuft unverändert weiter'},
    'What the session runs with now': {
        'en': 'What the session runs with now',
        'de': 'Womit die Sitzung jetzt läuft'},
    'What {name} runs with cannot be shown on the Board: the saved board is shown.': {
        'en': 'What {name} runs with cannot be shown on the Board: the saved board is shown.',
        'de': 'Womit {name} läuft, kann das Board nicht zeigen: Das gespeicherte Board wird gezeigt.'},
    'Active board of {name}: what this session runs with now (started {time}, {count} changes since)': {
        'en': 'Active board of {name}: what this session runs with now (started {time}, {count} changes since)',
        'de': 'Aktives Board von {name}: womit diese Sitzung jetzt läuft (gestartet {time}, seitdem {count} Änderungen)'},
    'Active board of {name}: what this sandbox runs with now (started {time}, {count} changes since)': {
        'en': 'Active board of {name}: what this sandbox runs with now (started {time}, {count} changes since)',
        'de': 'Aktives Board von {name}: womit diese Sandbox jetzt läuft (gestartet {time}, seitdem {count} Änderungen)'},
    "Its run recorded no start options (an older sandbox-ai): its session's saved options stand for them.": {
        'en': "Its run recorded no start options (an older sandbox-ai): its session's saved options stand for them.",
        'de': 'Sein Lauf hat keine Startoptionen festgehalten (ein älteres sandbox-ai): Die gespeicherten Optionen seiner Sitzung stehen dafür.'},
    'Not shown (their values are never recorded): {options}': {
        'en': 'Not shown (their values are never recorded): {options}',
        'de': 'Nicht gezeigt (ihre Werte werden nie festgehalten): {options}'},
    'Differs from the saved board - only in the session: {session}; only on the saved board: {saved}': {
        'en': 'Differs from the saved board - only in the session: {session}; only on the saved board: {saved}',
        'de': 'Weicht vom gespeicherten Board ab - nur in der Sitzung: {session}; nur auf dem gespeicherten Board: {saved}'},
    'sandbox-ai on {host} does not report what a session runs with (an older version): the saved board is shown.': {
        'en': 'sandbox-ai on {host} does not report what a session runs with (an older version): the saved board is shown.',
        'de': 'sandbox-ai auf {host} meldet nicht, womit eine Sitzung läuft (eine ältere Version): Das gespeicherte Board wird gezeigt.'},
    'What {name} runs with could not be read ({error}): the saved board is shown.': {
        'en': 'What {name} runs with could not be read ({error}): the saved board is shown.',
        'de': 'Womit {name} läuft, ließ sich nicht lesen ({error}): Das gespeicherte Board wird gezeigt.'},
    'Tor': {
        'en': 'Tor',
        'de': 'Tor'},
    'Container': {
        'en': 'Container',
        'de': 'Container'},
    'every connection passes it': {
        'en': 'every connection passes it',
        'de': 'jede Verbindung geht durch ihn'},
    'profile {name}: every connection leaves through it': {
        'en': 'profile {name}: every connection leaves through it',
        'de': 'Profil {name}: jede Verbindung geht durch ihn hinaus'},
    'every connection leaves through Tor': {
        'en': 'every connection leaves through Tor',
        'de': 'jede Verbindung geht durch Tor hinaus'},
    "port {port} on this sandbox's loopback": {
        'en': "port {port} on this sandbox's loopback",
        'de': 'Port {port} auf dem Loopback dieser Sandbox'},
    'mounted into the sandbox': {
        'en': 'mounted into the sandbox',
        'de': 'in die Sandbox eingehängt'},
    "its files in the agent's HOME": {
        'en': "its files in the agent's HOME",
        'de': 'seine Dateien im HOME des Agenten'},
    'a folder of its host, mounted': {
        'en': 'a folder of its host, mounted',
        'de': 'ein Ordner seines Hosts, eingehängt'},
    'a device of its host, passed in': {
        'en': 'a device of its host, passed in',
        'de': 'ein Gerät seines Hosts, durchgereicht'},
    'reached through the proxy': {
        'en': 'reached through the proxy',
        'de': 'über den Proxy erreicht'},
    "a display in the agent's container": {
        'en': "a display in the agent's container",
        'de': 'ein Bildschirm im Container des Agenten'},
    'Right-click: what can be done with it; Show on the Board selects it on the active board.': {
        'en': 'Right-click: what can be done with it; Show on the Board selects it on the active board.',
        'de': 'Rechtsklick: was sich damit tun lässt; Auf dem Board zeigen wählt es auf dem aktiven Board aus.'},
    'Only what was added while it runs is taken out now; the rest goes with a restart.': {
        'en': 'Only what was added while it runs is taken out now; the rest goes with a restart.',
        'de': 'Jetzt herausgenommen wird nur, was während des Laufs hinzukam; der Rest geht mit einem Neustart.'},
    'a process of its own (Bubblewrap)': {
        'en': 'a process of its own (Bubblewrap)',
        'de': 'ein eigener Prozess (Bubblewrap)'},
    'its container {name}': {
        'en': 'its container {name}',
        'de': 'sein Container {name}'},
    '{browser}, used by {who}': {
        'en': '{browser}, used by {who}',
        'de': '{browser}, benutzt von {who}'},
    'image {image}, ports {ports}': {
        'en': 'image {image}, ports {ports}',
        'de': 'Image {image}, Ports {ports}'},
    'image {image}': {
        'en': 'image {image}',
        'de': 'Image {image}'},
    'a container of its pod (service {name})': {
        'en': 'a container of its pod (service {name})',
        'de': 'ein Container seines Pods (Dienst {name})'},
    'a container of its pod': {
        'en': 'a container of its pod',
        'de': 'ein Container seines Pods'},
    'Named by {option} ({how})': {
        'en': 'Named by {option} ({how})',
        'de': 'Genannt von {option} ({how})'},
    'It runs, but no option of its start names it and none was added: look at it (`sandbox-ai session parts`).': {
        'en': 'It runs, but no option of its start names it and none was added: look at it (`sandbox-ai session parts`).',
        'de': 'Es läuft, aber keine Option seines Starts nennt es und keine kam hinzu: Sehen Sie es sich an (`sandbox-ai session parts`).'},
    'Its container: {name}': {
        'en': 'Its container: {name}',
        'de': 'Sein Container: {name}'},
    'What runs': {
        'en': 'What runs',
        'de': 'Was läuft'},
    'Not running: {why}': {
        'en': 'Not running: {why}',
        'de': 'Läuft nicht: {why}'},
    'sandbox-ai on {host} does not report the parts that run (an older version).': {
        'en': 'sandbox-ai on {host} does not report the parts that run (an older version).',
        'de': 'sandbox-ai auf {host} meldet die laufenden Teile nicht (eine ältere Version).'},
    'What runs for it could not be read: {error}': {
        'en': 'What runs for it could not be read: {error}',
        'de': 'Was dafür läuft, ließ sich nicht lesen: {error}'},
    'Remove now': {
        'en': 'Remove now',
        'de': 'Jetzt entfernen'},
    'Show its browser': {
        'en': 'Show its browser',
        'de': 'Seinen Browser zeigen'},
    'its start': {
        'en': 'its start',
        'de': 'sein Start'},
    'added while it runs': {
        'en': 'added while it runs',
        'de': 'während des Laufs hinzugefügt'},
    'Its sandbox-ai does not report the parts that run (an older version).': {
        'en': 'Its sandbox-ai does not report the parts that run (an older version).',
        'de': 'Sein sandbox-ai meldet die laufenden Teile nicht (eine ältere Version).'},
    "Open its board in the sandbox's browser": {
        'en': "Open its board in the sandbox's browser",
        'de': 'Sein Board im Browser der Sandbox öffnen'},
    'Which browser opens now?': {
        'en': 'Which browser opens now?',
        'de': 'Welcher Browser startet jetzt?'},
    'Which browser opens now in {start}? It runs beside the agent, on its network, and goes with the run.': {
        'en': 'Which browser opens now in {start}? It runs beside the agent, on its network, and goes with the run.',
        'de': 'Welcher Browser startet jetzt in {start}? Er läuft neben dem Agenten, in dessen Netz, und endet mit dem Lauf.'},
    'You, or the agent too (DevTools). Sites see an ordinary Chromium.': {
        'en': 'You, or the agent too (DevTools). Sites see an ordinary Chromium.',
        'de': 'Sie, oder auch der Agent (DevTools). Websites sehen ein gewöhnliches Chromium.'},
    'You, or the agent too (WebDriver BiDi). Sites see an ordinary Firefox.': {
        'en': 'You, or the agent too (WebDriver BiDi). Sites see an ordinary Firefox.',
        'de': 'Sie, oder auch der Agent (WebDriver BiDi). Websites sehen ein gewöhnliches Firefox.'},
    'You, or the agent too. Behind Tor sites see a Tor exit, but can fingerprint it.': {
        'en': 'You, or the agent too. Behind Tor sites see a Tor exit, but can fingerprint it.',
        'de': 'Sie, oder auch der Agent. Hinter Tor sehen Websites einen Tor-Ausgang, können den Browser aber am Fingerabdruck wiedererkennen.'},
    'AI sandbox {name}: its browser ({kind})': {
        'en': 'AI sandbox {name}: its browser ({kind})',
        'de': 'KI-Sandbox {name}: ihr Browser ({kind})'},
    'Back to its place (Shift+F11)': {
        'en': 'Back to its place (Shift+F11)',
        'de': 'Zurück an seinen Platz (Umschalt+F11)'},
    'Back to its size (Shift+F11)': {
        'en': 'Back to its size (Shift+F11)',
        'de': 'Zurück auf seine Größe (Umschalt+F11)'},
    'Display size': {
        'en': 'Display size',
        'de': 'Anzeigegröße'},
    'Fit the display to the view': {
        'en': 'Fit the display to the view',
        'de': 'Anzeige an die Ansicht anpassen'},
    "Its browser was started by an older sandbox-ai, which keeps the display's size (it is scaled to the view): stop and start its browser again.": {
        'en': "Its browser was started by an older sandbox-ai, which keeps the display's size (it is scaled to the view): stop and start its browser again.",
        'de': 'Ihr Browser wurde von einem älteren sandbox-ai gestartet, der die Größe der Anzeige beibehält (sie wird auf die Ansicht skaliert): Stoppen und starten Sie ihren Browser neu.'},
    'Its display keeps its size: {why}': {
        'en': 'Its display keeps its size: {why}',
        'de': 'Ihre Anzeige behält ihre Größe: {why}'},
    'Leave full screen': {
        'en': 'Leave full screen',
        'de': 'Vollbild verlassen'},
    'The browser fills the screen, in its frame (Shift+F11)': {
        'en': 'The browser fills the screen, in its frame (Shift+F11)',
        'de': 'Der Browser füllt den Bildschirm, in seinem Rahmen (Umschalt+F11)'},
    'The browser fills this window, in its frame (Shift+F11); Restore puts it back': {
        'en': 'The browser fills this window, in its frame (Shift+F11); Restore puts it back',
        'de': 'Der Browser füllt dieses Fenster, in seinem Rahmen (Umschalt+F11); Wiederherstellen setzt ihn zurück'},
    "The browser's display itself at another size, not only scaled: fit to this view, or a fixed size (kept for this session)": {
        'en': "The browser's display itself at another size, not only scaled: fit to this view, or a fixed size (kept for this session)",
        'de': 'Die Anzeige des Browsers selbst in einer anderen Größe, nicht nur skaliert: an diese Ansicht angepasst oder eine feste Größe (für diese Sitzung gespeichert)'},
    'The display did not take {width}×{height}: {why}': {
        'en': 'The display did not take {width}×{height}: {why}',
        'de': 'Die Anzeige hat {width}×{height} nicht übernommen: {why}'},
    "The display's size could not be asked for: {why}": {
        'en': "The display's size could not be asked for: {why}",
        'de': 'Die Größe der Anzeige ließ sich nicht anfordern: {why}'},
    'behind Tor': {
        'en': 'behind Tor',
        'de': 'hinter Tor'},
    'driven by the agent': {
        'en': 'driven by the agent',
        'de': 'vom Agenten gesteuert'},
    'for you and the agent': {
        'en': 'for you and the agent',
        'de': 'für Sie und den Agenten'},
    'for you only': {
        'en': 'for you only',
        'de': 'nur für Sie'},
    'its runtime did not answer': {
        'en': 'its runtime did not answer',
        'de': 'seine Laufzeit hat nicht geantwortet'},
    '{width}×{height}': {
        'en': '{width}×{height}',
        'de': '{width}×{height}'},
    "OpenHands' Agent Canvas": {
        'en': "OpenHands' Agent Canvas",
        'de': 'Agent Canvas von OpenHands'},
    'It opens on {page} ({address} is this sandbox, not your machine).': {
        'en': 'It opens on {page} ({address} is this sandbox, not your machine).',
        'de': 'Er öffnet sich auf {page} ({address} ist diese Sandbox, nicht Ihr Rechner).'},
    "127.0.0.1 in this browser is the sandbox's own loopback - what the agent, Cairn or a service serves there -, never your machine's.": {
        'en': "127.0.0.1 in this browser is the sandbox's own loopback - what the agent, Cairn or a service serves there -, never your machine's.",
        'de': '127.0.0.1 ist in diesem Browser das eigene Loopback der Sandbox - was der Agent, Cairn oder ein Dienst dort anbietet -, nie das Ihres Rechners.'},
    "Except the ports released to your machine's loopback: {ports} (--allow-host-port).": {
        'en': "Except the ports released to your machine's loopback: {ports} (--allow-host-port).",
        'de': 'Außer den Ports, die zum Loopback Ihres Rechners freigegeben sind: {ports} (--allow-host-port).'},
    "Tor Browser goes straight to Tor's SocksPort, past the connection proxy: what passes it is not inspected, and the allow-list, the DNS blocklists, the secret guard and the privacy check of uploads do not apply to it": {
        'en': "Tor Browser goes straight to Tor's SocksPort, past the connection proxy: what passes it is not inspected, and the allow-list, the DNS blocklists, the secret guard and the privacy check of uploads do not apply to it",
        'de': 'Der Tor Browser geht direkt zu Tors SocksPort, am Verbindungs-Proxy vorbei: Was durch ihn geht, wird nicht untersucht, und Freigabeliste, DNS-Sperrlisten, Geheimnis-Wächter und die Datenschutzprüfung von Uploads gelten für ihn nicht'},
    "Tor Browser runs only with a Tor profile as the VPN: it starts no tor of its own and reaches the internet only through the Tor container's SocksPort.": {
        'en': "Tor Browser runs only with a Tor profile as the VPN: it starts no tor of its own and reaches the internet only through the Tor container's SocksPort.",
        'de': 'Der Tor Browser läuft nur mit einem Tor-Profil als VPN: Er startet kein eigenes tor und erreicht das Internet nur über den SocksPort des Tor-Containers.'},
    'Tor Browser runs only with a Tor profile as the VPN; {profile} is a {kind} profile.': {
        'en': 'Tor Browser runs only with a Tor profile as the VPN; {profile} is a {kind} profile.',
        'de': 'Der Tor Browser läuft nur mit einem Tor-Profil als VPN; {profile} ist ein {kind}-Profil.'},
    'The agent drives Tor Browser: it is not inspected by the connection proxy at all - the allow-list, the DNS blocklists, the secret guard, canaries, the privacy check and approvals do not apply - it can change its settings, and sites can tell it is driven - keep its security level.': {
        'en': 'The agent drives Tor Browser: it is not inspected by the connection proxy at all - the allow-list, the DNS blocklists, the secret guard, canaries, the privacy check and approvals do not apply - it can change its settings, and sites can tell it is driven - keep its security level.',
        'de': 'Der Agent steuert den Tor Browser: Der Verbindungs-Proxy prüft ihn gar nicht - Freigabeliste, DNS-Sperrlisten, Geheimnis-Wächter, Canaries, Datenschutzprüfung und Rückfragen gelten nicht -, er kann seine Einstellungen ändern, und Websites können erkennen, dass er gesteuert wird - behalten Sie seine Sicherheitsstufe.'},
    "The security level is Tor Browser's: choose Tor Browser as the browser, or leave it empty.": {
        'en': "The security level is Tor Browser's: choose Tor Browser as the browser, or leave it empty.",
        'de': 'Die Sicherheitsstufe ist die des Tor Browsers: Wählen Sie den Tor Browser als Browser, oder lassen Sie sie leer.'},
    "Tor Browser's security level": {
        'en': "Tor Browser's security level",
        'de': 'Sicherheitsstufe des Tor Browsers'},
    "Tor Browser only: safer (the default) turns JavaScript's JIT off and JavaScript on sites without HTTPS; safest turns JavaScript off everywhere.": {
        'en': "Tor Browser only: safer (the default) turns JavaScript's JIT off and JavaScript on sites without HTTPS; safest turns JavaScript off everywhere.",
        'de': 'Nur Tor Browser: safer (der Standard) schaltet den JIT von JavaScript ab und JavaScript auf Seiten ohne HTTPS; safest schaltet JavaScript überall ab.'},
    'safer (the default)': {
        'en': 'safer (the default)',
        'de': 'safer (der Standard)'},
    'standard': {
        'en': 'standard',
        'de': 'standard'},
    'safest': {
        'en': 'safest',
        'de': 'safest'},
    "This is Tor Browser, yours alone: it goes straight to Tor's SocksPort, past the connection proxy - what passes it is not inspected and not seen by the privacy check of uploads; approvals, canaries, the allow-list, the DNS blocklists and the secret guard do not apply. sandbox-ai net cut still stops it.": {
        'en': "This is Tor Browser, yours alone: it goes straight to Tor's SocksPort, past the connection proxy - what passes it is not inspected and not seen by the privacy check of uploads; approvals, canaries, the allow-list, the DNS blocklists and the secret guard do not apply. sandbox-ai net cut still stops it.",
        'de': 'Das ist der Tor Browser, Ihrer allein: Er geht direkt zu Tors SocksPort, am Verbindungs-Proxy vorbei - was durch ihn geht, wird nicht untersucht und von der Datenschutzprüfung von Uploads nicht gesehen; Rückfragen, Canaries, Freigabeliste, DNS-Sperrlisten und Geheimnis-Wächter gelten nicht. sandbox-ai net cut hält ihn trotzdem an.'},
    'Starts Tor Browser again on new Tor circuits for every site; a fresh profile is emptied first (its cookies, cache and history go), a kept one stays': {
        'en': 'Starts Tor Browser again on new Tor circuits for every site; a fresh profile is emptied first (its cookies, cache and history go), a kept one stays',
        'de': 'Startet den Tor Browser neu, mit neuen Tor-Circuits für jede Seite; ein frisches Profil wird vorher geleert (Cookies, Cache und Verlauf sind weg), ein behaltenes bleibt'},
    'Its display was not started: {why}': {
        'en': 'Its display was not started: {why}',
        'de': 'Seine Anzeige wurde nicht gestartet: {why}'},
    'No new identity: {why}': {
        'en': 'No new identity: {why}',
        'de': 'Keine neue Identität: {why}'},
    'A new identity: Tor Browser starts again…': {
        'en': 'A new identity: Tor Browser starts again…',
        'de': 'Eine neue Identität: Der Tor Browser startet neu…'},
    "Only with a Tor profile as the VPN: Tor Browser starts no tor of its own, it reaches the internet only through the Tor container's SocksPort": {
        'en': "Only with a Tor profile as the VPN: Tor Browser starts no tor of its own, it reaches the internet only through the Tor container's SocksPort",
        'de': 'Nur mit einem Tor-Profil als VPN: Der Tor Browser startet kein eigenes tor, er erreicht das Internet nur über den SocksPort des Tor-Containers'},
    'Tor Browser (sandbox-ai build torbrowser): for you alone, with a Tor profile as the VPN; past the connection proxy - not inspected': {
        'en': 'Tor Browser (sandbox-ai build torbrowser): for you alone, with a Tor profile as the VPN; past the connection proxy - not inspected',
        'de': 'Tor Browser (sandbox-ai build torbrowser): für Sie allein, mit einem Tor-Profil als VPN; am Verbindungs-Proxy vorbei - nicht untersucht'},
    'You, or the agent too, only behind Tor. Every user looks alike to sites (less so while the agent drives it); the proxy does not inspect it.': {
        'en': 'You, or the agent too, only behind Tor. Every user looks alike to sites (less so while the agent drives it); the proxy does not inspect it.',
        'de': 'Sie, oder auch der Agent, nur hinter Tor. Für Websites sehen alle Nutzer gleich aus (weniger, solange der Agent ihn steuert); der Proxy untersucht ihn nicht.'},
    'Only in a Tor start (a Tor profile as its VPN): Tor Browser starts no tor of its own.': {
        'en': 'Only in a Tor start (a Tor profile as its VPN): Tor Browser starts no tor of its own.',
        'de': 'Nur in einem Tor-Start (ein Tor-Profil als VPN): Der Tor Browser startet kein eigenes tor.'},
    'Tor Browser': {
        'en': 'Tor Browser',
        'de': 'Tor Browser'},
    'No longer open: it was answered elsewhere, withdrawn or its sandbox ended. Nothing to answer.': {
        'en': 'No longer open: it was answered elsewhere, withdrawn or its sandbox ended. Nothing to answer.',
        'de': 'Nicht mehr offen: Sie wurde anderswo beantwortet, zurückgezogen oder ihre Sandbox ist beendet. Nichts zu beantworten.'},
    'Answered: {done} of {total}.': {
        'en': 'Answered: {done} of {total}.',
        'de': 'Beantwortet: {done} von {total}.'},
    'No longer open (answered elsewhere, withdrawn or ended), nothing to answer: {count}.': {
        'en': 'No longer open (answered elsewhere, withdrawn or ended), nothing to answer: {count}.',
        'de': 'Nicht mehr offen (anderswo beantwortet, zurückgezogen oder beendet), nichts zu beantworten: {count}.'},
    'Not answered: {count} ({why})': {
        'en': 'Not answered: {count} ({why})',
        'de': 'Nicht beantwortet: {count} ({why})'},
    'Log…': {
        'en': 'Log…',
        'de': 'Protokoll…'},
    'What the server selected said and what went wrong: its own error output, its failed tool calls with their error text, why it ended, what its rules refused (sandbox-ai mcp logs)': {
        'en': 'What the server selected said and what went wrong: its own error output, its failed tool calls with their error text, why it ended, what its rules refused (sandbox-ai mcp logs)',
        'de': 'Was der ausgewählte Server sagte und was schiefging: seine eigene Fehlerausgabe, seine fehlgeschlagenen Tool-Aufrufe mit ihrem Fehlertext, warum er endete, was seine Regeln ablehnten (sandbox-ai mcp logs)'},
    'Log of {name}': {
        'en': 'Log of {name}',
        'de': 'Protokoll von {name}'},
    'Its log cannot be read: {reason}': {
        'en': 'Its log cannot be read: {reason}',
        'de': 'Sein Protokoll lässt sich nicht lesen: {reason}'},


    'Not sent: the note is larger than {limit} characters.': {
        'en': 'Not sent: the note is larger than {limit} characters.',
        'de': 'Nicht gesendet: Die Notiz ist größer als {limit} Zeichen.'},
    'Sent as one line: the program has not asked for bracketed paste (a line break would act as Enter).': {
        'en': 'Sent as one line: the program has not asked for bracketed paste (a line break would act as Enter).',
        'de': 'Als eine Zeile gesendet: Das Programm hat kein Bracketed Paste verlangt (ein Zeilenumbruch wirkte als Enter).'},
    'The session names no workspace: send the note as text instead.': {
        'en': 'The session names no workspace: send the note as text instead.',
        'de': 'Die Sitzung nennt keinen Arbeitsordner: Senden Sie die Notiz stattdessen als Text.'},
    'Notes: {session}': {
        'en': 'Notes: {session}',
        'de': 'Notizen: {session}'},
    'New…': {
        'en': 'New…',
        'de': 'Neu…'},
    'Write the note here (Markdown); it is kept as you type.': {
        'en': 'Write the note here (Markdown); it is kept as you type.',
        'de': 'Schreiben Sie die Notiz hier (Markdown); sie wird beim Tippen gespeichert.'},
    "The agent's terminal tab the note goes to (the session's tabs open now)": {
        'en': "The agent's terminal tab the note goes to (the session's tabs open now)",
        'de': 'Der Terminal-Tab des Agenten, an den die Notiz geht (die jetzt offenen Tabs der Sitzung)'},
    'As a file (notes/NAME.md in the workspace, its path typed in)': {
        'en': 'As a file (notes/NAME.md in the workspace, its path typed in)',
        'de': 'Als Datei (notes/NAME.md im Arbeitsordner, ihr Pfad wird eingetippt)'},
    'Press Enter after it': {
        'en': 'Press Enter after it',
        'de': 'Danach Enter drücken'},
    'Send to agent': {
        'en': 'Send to agent',
        'de': 'An den Agenten senden'},
    "Name (letters, digits, space, '_', '.', '-'; up to 64):": {
        'en': "Name (letters, digits, space, '_', '.', '-'; up to 64):",
        'de': "Name (Buchstaben, Ziffern, Leerzeichen, '_', '.', '-'; bis 64):"},
    'New note': {
        'en': 'New note',
        'de': 'Neue Notiz'},
    'Rename note': {
        'en': 'Rename note',
        'de': 'Notiz umbenennen'},
    '{host} is not a host reached over SSH: send the note as text instead.': {
        'en': '{host} is not a host reached over SSH: send the note as text instead.',
        'de': '{host} ist kein über SSH erreichter Rechner: Senden Sie die Notiz stattdessen als Text.'},
    'Not a name for a note: {name}': {
        'en': 'Not a name for a note: {name}',
        'de': 'Kein Name für eine Notiz: {name}'},
    'Delete the note {name}?': {
        'en': 'Delete the note {name}?',
        'de': 'Die Notiz {name} löschen?'},
    'No terminal tab of this session is open': {
        'en': 'No terminal tab of this session is open',
        'de': 'Kein Terminal-Tab dieser Sitzung ist offen'},
    'No terminal tab of this session is open: open it in Terminals, then send.': {
        'en': 'No terminal tab of this session is open: open it in Terminals, then send.',
        'de': 'Kein Terminal-Tab dieser Sitzung ist offen: Öffnen Sie ihn unter Terminals und senden Sie dann.'},
    'Written as {path}; its path typed in.': {
        'en': 'Written as {path}; its path typed in.',
        'de': 'Als {path} geschrieben; ihr Pfad wurde eingetippt.'},
    'A note named {name} is there already.': {
        'en': 'A note named {name} is there already.',
        'de': 'Eine Notiz namens {name} gibt es schon.'},
    'Not renamed: {error}': {
        'en': 'Not renamed: {error}',
        'de': 'Nicht umbenannt: {error}'},
    'Sent to {tab}.': {
        'en': 'Sent to {tab}.',
        'de': 'An {tab} gesendet.'},
    'That terminal tab is closed.': {
        'en': 'That terminal tab is closed.',
        'de': 'Dieser Terminal-Tab ist geschlossen.'},
    'Not written into the workspace: {error}': {
        'en': 'Not written into the workspace: {error}',
        'de': 'Nicht in den Arbeitsordner geschrieben: {error}'},
    'Notes…': {
        'en': 'Notes…',
        'de': 'Notizen…'},
    "The session's notes (Markdown), kept on this machine; each can be sent to one of its agents": {
        'en': "The session's notes (Markdown), kept on this machine; each can be sent to one of its agents",
        'de': 'Die Notizen der Sitzung (Markdown), auf diesem Rechner gespeichert; jede kann an einen ihrer Agenten gesendet werden'},


    'Swap agent…': {
        'en': 'Swap agent…',
        'de': 'Agent austauschen…'},
    'Swap agent': {
        'en': 'Swap agent',
        'de': 'Agent austauschen'},
    "Another agent instead of the selected session's own: it is started again with it, everything else kept; the old agent's HOME and conversation are kept for a swap back (sandbox-ai agents swap)": {
        'en': "Another agent instead of the selected session's own: it is started again with it, everything else kept; the old agent's HOME and conversation are kept for a swap back (sandbox-ai agents swap)",
        'de': 'Ein anderer Agent statt des eigenen der gewählten Sitzung: Sie wird mit ihm neu gestartet, alles andere bleibt; HOME und Unterhaltung des alten Agenten bleiben für einen Rücktausch erhalten (sandbox-ai agents swap)'},
    'Swap the agent of {start}': {
        'en': 'Swap the agent of {start}',
        'de': 'Agent von {start} austauschen'},
    'New agent': {
        'en': 'New agent',
        'de': 'Neuer Agent'},
    "Its agent now: {agent}. The session is started again with the new one; its workspaces, mounts, network rules, MCP servers, services, approvals and name stay. The new agent gets a HOME of its own; {agent}'s HOME and conversation are kept and come back when you swap back.": {
        'en': "Its agent now: {agent}. The session is started again with the new one; its workspaces, mounts, network rules, MCP servers, services, approvals and name stay. The new agent gets a HOME of its own; {agent}'s HOME and conversation are kept and come back when you swap back.",
        'de': 'Ihr Agent jetzt: {agent}. Die Sitzung wird mit dem neuen neu gestartet; ihre Arbeitsordner, Mounts, Netzregeln, MCP-Server, Dienste, Freigaben und ihr Name bleiben. Der neue Agent bekommt ein eigenes HOME; HOME und Unterhaltung von {agent} bleiben erhalten und kommen beim Rücktausch zurück.'},
    '{agent} takes the place of {old} in {start}: the session is stopped and started again with {agent} (a restart: what runs in it now ends).': {
        'en': '{agent} takes the place of {old} in {start}: the session is stopped and started again with {agent} (a restart: what runs in it now ends).',
        'de': '{agent} tritt in {start} an die Stelle von {old}: Die Sitzung wird gestoppt und mit {agent} neu gestartet (ein Neustart: was jetzt darin läuft, endet).'},
    '{agent} takes the place of {old} in {start}: the session starts with {agent}.': {
        'en': '{agent} takes the place of {old} in {start}: the session starts with {agent}.',
        'de': '{agent} tritt in {start} an die Stelle von {old}: Die Sitzung startet mit {agent}.'},
    'Its workspaces, mounts, network rules, MCP servers, services, approvals and name stay.': {
        'en': 'Its workspaces, mounts, network rules, MCP servers, services, approvals and name stay.',
        'de': 'Ihre Arbeitsordner, Mounts, Netzregeln, MCP-Server, Dienste, Freigaben und ihr Name bleiben.'},
    '{agent} gets back the HOME and conversation it had in this session.': {
        'en': '{agent} gets back the HOME and conversation it had in this session.',
        'de': '{agent} bekommt das HOME und die Unterhaltung zurück, die er in dieser Sitzung hatte.'},
    '{agent} gets a HOME of its own (its login copied in, as at any start).': {
        'en': '{agent} gets a HOME of its own (its login copied in, as at any start).',
        'de': '{agent} bekommt ein eigenes HOME (seine Anmeldung hineinkopiert, wie bei jedem Start).'},
    "{old}'s HOME and conversation are kept: swapping back brings them back.": {
        'en': "{old}'s HOME and conversation are kept: swapping back brings them back.",
        'de': 'HOME und Unterhaltung von {old} bleiben erhalten: Ein Rücktausch bringt sie zurück.'},
    'The conversations of its companions are in that HOME and go with it.': {
        'en': 'The conversations of its companions are in that HOME and go with it.',
        'de': 'Die Unterhaltungen seiner Begleiter liegen in diesem HOME und gehen mit ihm.'},
    'Kept for {old}, not given to {agent}: {options}.': {
        'en': 'Kept for {old}, not given to {agent}: {options}.',
        'de': 'Für {old} aufgehoben, {agent} nicht gegeben: {options}.'},
    'Select a kept start (a session) first.': {
        'en': 'Select a kept start (a session) first.',
        'de': 'Wählen Sie zuerst einen behaltenen Start (eine Sitzung).'},
    'Swap to {agent}': {
        'en': 'Swap to {agent}',
        'de': 'Zu {agent} wechseln'},
    'Keep {agent}': {
        'en': 'Keep {agent}',
        'de': '{agent} behalten'},
    'Open its terminal': {
        'en': 'Open its terminal',
        'de': 'Sein Terminal öffnen'},
    "It has no terminal of its own (started with --no-companion-tabs, or by an older sandbox-ai): type its name in the session's shell, or restart the session.": {
        'en': "It has no terminal of its own (started with --no-companion-tabs, or by an older sandbox-ai): type its name in the session's shell, or restart the session.",
        'de': 'Er hat kein eigenes Terminal (gestartet mit --no-companion-tabs oder von einem älteren sandbox-ai): Tippen Sie seinen Namen in der Shell der Sitzung, oder starten Sie die Sitzung neu.'},
    'its own terminal': {
        'en': 'its own terminal',
        'de': 'eigenes Terminal'},
    '{agent} in the sandbox of {name}: the same workspace, rules and network, used in a terminal of its own (sandbox-ai attach {name} --agent {agent})': {
        'en': '{agent} in the sandbox of {name}: the same workspace, rules and network, used in a terminal of its own (sandbox-ai attach {name} --agent {agent})',
        'de': '{agent} in der Sandbox von {name}: derselbe Arbeitsordner, dieselben Regeln und dasselbe Netz, bedient in einem eigenen Terminal (sandbox-ai attach {name} --agent {agent})'},
    'It has a terminal of its own: double-click (or right-click, Open its terminal) opens it in a tab.': {
        'en': 'It has a terminal of its own: double-click (or right-click, Open its terminal) opens it in a tab.',
        'de': 'Er hat ein eigenes Terminal: Ein Doppelklick (oder Rechtsklick, Sein Terminal öffnen) öffnet es in einem Tab.'},


    ' and {count} more': {
        'en': ' and {count} more',
        'de': ' und {count} weitere'},
    'The whole description': {
        'en': 'The whole description',
        'de': 'Die ganze Beschreibung'},
    'What fixes it': {
        'en': 'What fixes it',
        'de': 'Was es behebt'},
    'Fix…': {
        'en': 'Fix…',
        'de': 'Beheben…'},
    "Nothing sandbox-ai can make is missing for this board: see the launcher's verdict.": {
        'en': "Nothing sandbox-ai can make is missing for this board: see the launcher's verdict.",
        'de': 'Für dieses Board fehlt nichts, das sandbox-ai anlegen kann: siehe das Urteil des Launchers.'},
    'Everything the start lacks on its host is listed in one question - Fix all, Choose…, Cancel -, what you choose is made there, and the board is checked again. Nothing is started.': {
        'en': 'Everything the start lacks on its host is listed in one question - Fix all, Choose…, Cancel -, what you choose is made there, and the board is checked again. Nothing is started.',
        'de': 'Alles, was dem Start auf seinem Rechner fehlt, steht in einer Frage - Alles beheben, Auswählen…, Abbrechen -, was Sie wählen, wird dort angelegt, und das Board wird erneut geprüft. Gestartet wird nichts.'},
    'Looking on this computer for what fixes it…': {
        'en': 'Looking on this computer for what fixes it…',
        'de': 'Auf diesem Rechner wird gesucht, was es behebt…'},
    'Looking on {host} for what fixes it…': {
        'en': 'Looking on {host} for what fixes it…',
        'de': 'Auf {host} wird gesucht, was es behebt…'},
    'What the start lacks, and what Fix… does after your yes:': {
        'en': 'What the start lacks, and what Fix… does after your yes:',
        'de': 'Was dem Start fehlt, und was Beheben… nach Ihrem Ja tut:'},
    'Not done for you:': {
        'en': 'Not done for you:',
        'de': 'Nicht für Sie erledigt:'},
    'sandbox-ai has no fix of its own for this: change the board as the description says.': {
        'en': 'sandbox-ai has no fix of its own for this: change the board as the description says.',
        'de': 'sandbox-ai hat dafür keine eigene Korrektur: Ändern Sie das Board, wie die Beschreibung sagt.'},
    'No finding is chosen': {
        'en': 'No finding is chosen',
        'de': 'Kein Befund ist gewählt'},
    'the MCP servers {names} are not added on this computer': {
        'en': 'the MCP servers {names} are not added on this computer',
        'de': 'die MCP-Server {names} sind auf diesem Rechner nicht hinzugefügt'},
    'the MCP servers {names} are not added on {host}': {
        'en': 'the MCP servers {names} are not added on {host}',
        'de': 'die MCP-Server {names} sind auf {host} nicht hinzugefügt'},
    "The MCP servers {names} are defined by this project's file: the start reads them from it.": {
        'en': "The MCP servers {names} are defined by this project's file: the start reads them from it.",
        'de': 'Die MCP-Server {names} definiert die Datei dieses Projekts: Der Start liest sie daraus.'},
    'Not there yet: {list}. Start asks and makes it (a double click: details and Fix…).': {
        'en': 'Not there yet: {list}. Start asks and makes it (a double click: details and Fix…).',
        'de': 'Noch nicht da: {list}. Start fragt und legt es an (Doppelklick: Details und Beheben…).'},
    'This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the notes here and in the tab Preparing the start; the board is checked again when everything is there. Nothing starts by itself: Start starts it.': {
        'en': 'This start needs what is not there yet {place}:\n\n{list}\n\nDo it now? Its progress shows in the notes here and in the tab Preparing the start; the board is checked again when everything is there. Nothing starts by itself: Start starts it.',
        'de': 'Diesem Start fehlt {place} noch etwas:\n\n{list}\n\nJetzt erledigen? Der Fortschritt steht in den Hinweisen hier und im Tab Der Start wird vorbereitet; das Board wird erneut geprüft, sobald alles da ist. Von selbst startet nichts: Start startet es.'},


    'The running browser of {start}': {
        'en': 'The running browser of {start}',
        'de': 'Der laufende Browser von {start}'},
    'Stopping its browser…': {
        'en': 'Stopping its browser…',
        'de': 'Sein Browser wird gestoppt…'},
    'Another browser for {start}': {
        'en': 'Another browser for {start}',
        'de': 'Anderer Browser für {start}'},
    'Which browser replaces the {kind} of {start}? That one ends (its open pages, and with a fresh profile its cookies and history, go); the new one runs beside the agent, on its network, and goes with the run.': {
        'en': 'Which browser replaces the {kind} of {start}? That one ends (its open pages, and with a fresh profile its cookies and history, go); the new one runs beside the agent, on its network, and goes with the run.',
        'de': 'Welcher Browser ersetzt den Browser ({kind}) von {start}? Dieser endet (seine offenen Seiten, bei einem frischen Profil auch Cookies und Verlauf, gehen verloren); der neue läuft neben dem Agenten, in dessen Netz, und endet mit dem Lauf.'},
    'Replace it': {
        'en': 'Replace it',
        'de': 'Ersetzen'},
    'Stop the browser of {name}? Its open pages go, and with a fresh profile its cookies and history.': {
        'en': 'Stop the browser of {name}? Its open pages go, and with a fresh profile its cookies and history.',
        'de': 'Browser von {name} stoppen? Seine offenen Seiten gehen verloren, bei einem frischen Profil auch Cookies und Verlauf.'},
    'Stop its browser': {
        'en': 'Stop its browser',
        'de': 'Seinen Browser stoppen'},
    'Its browser did not stop: {why}': {
        'en': 'Its browser did not stop: {why}',
        'de': 'Sein Browser ist nicht gestoppt: {why}'},
    'Its browser was stopped.': {
        'en': 'Its browser was stopped.',
        'de': 'Sein Browser wurde gestoppt.'},
    "The browser of {name} (its own container in the sandbox's pod). {control} Right click: Open in its own window, Reconnect, Other browser…, Stop its browser, Close tab": {
        'en': "The browser of {name} (its own container in the sandbox's pod). {control} Right click: Open in its own window, Reconnect, Other browser…, Stop its browser, Close tab",
        'de': 'Der Browser von {name} (ein eigener Container im Pod der Sandbox). {control} Rechtsklick: In eigenem Fenster öffnen, Neu verbinden, Anderer Browser…, Seinen Browser stoppen, Tab schließen'},
    'It has no browser now.': {
        'en': 'It has no browser now.',
        'de': 'Er hat jetzt keinen Browser.'},
    'Open its browser': {
        'en': 'Open its browser',
        'de': 'Seinen Browser öffnen'},
    'Start its browser…': {
        'en': 'Start its browser…',
        'de': 'Seinen Browser starten…'},
    "The browser's display as WIDTH×HEIGHT, from {low} to {high} (e.g. 1600x1000):": {
        'en': "The browser's display as WIDTH×HEIGHT, from {low} to {high} (e.g. 1600x1000):",
        'de': 'Die Anzeige des Browsers als BREITE×HÖHE, von {low} bis {high} (z. B. 1600x1000):'},
    "Reconnecting to the browser's display…": {
        'en': "Reconnecting to the browser's display…",
        'de': 'Die Verbindung zur Anzeige des Browsers wird neu aufgebaut…'},
    "The browser's display did not answer": {
        'en': "The browser's display did not answer",
        'de': 'Die Anzeige des Browsers antwortet nicht'},
    'Not a size the display can have: {text} (from {low} to {high})': {
        'en': 'Not a size the display can have: {text} (from {low} to {high})',
        'de': 'Keine Größe, die die Anzeige haben kann: {text} (von {low} bis {high})'},
    'Reconnecting…': {
        'en': 'Reconnecting…',
        'de': 'Verbinde neu…'},
    'Reconnected: {width}×{height}': {
        'en': 'Reconnected: {width}×{height}',
        'de': 'Neu verbunden: {width}×{height}'},
    'Other size…': {
        'en': 'Other size…',
        'de': 'Andere Größe…'},
    'Other size: {width}×{height}…': {
        'en': 'Other size: {width}×{height}…',
        'de': 'Andere Größe: {width}×{height}…'},
    'Tor log': {
        'en': 'Tor log',
        'de': 'Tor-Log'},
    'What the tor of a start behind Tor says in its own log: notices, warnings, errors, read from its Tor container ({command})': {
        'en': 'What the tor of a start behind Tor says in its own log: notices, warnings, errors, read from its Tor container ({command})',
        'de': 'Was das Tor eines Starts hinter Tor in seinem eigenen Log sagt: Hinweise, Warnungen, Fehler, gelesen aus seinem Tor-Container ({command})'},
    'Only a session or run behind Tor has a Tor log (start it with --vpn and a Tor profile).': {
        'en': 'Only a session or run behind Tor has a Tor log (start it with --vpn and a Tor profile).',
        'de': 'Nur eine Sitzung oder ein Lauf hinter Tor hat ein Tor-Log (mit --vpn und einem Tor-Profil starten).'},
    'Only while it runs: tor and its log go with its Tor container.': {
        'en': 'Only while it runs: tor and its log go with its Tor container.',
        'de': 'Nur solange er läuft: Tor und sein Log gehen mit seinem Tor-Container.'},
    'What tor itself says of its state is read from it (its control socket); right-click: Tor status… (its circuits and warnings, New circuits), the Tor log.': {
        'en': 'What tor itself says of its state is read from it (its control socket); right-click: Tor status… (its circuits and warnings, New circuits), the Tor log.',
        'de': 'Was Tor selbst über seinen Zustand sagt, wird von ihm selbst gelesen (sein Control-Socket); Rechtsklick: Tor-Status… (seine Schaltkreise und Warnungen, Neue Schaltkreise), das Tor-Log.'},
    'Tor status…': {
        'en': 'Tor status…',
        'de': 'Tor-Status…'},
    'Tor works': {
        'en': 'Tor works',
        'de': 'Tor funktioniert'},
    'Tor is starting': {
        'en': 'Tor is starting',
        'de': 'Tor startet'},
    'Tor has no circuit': {
        'en': 'Tor has no circuit',
        'de': 'Tor hat keinen Schaltkreis'},
    'Tor does not answer': {
        'en': 'Tor does not answer',
        'de': 'Tor antwortet nicht'},
    'Tor: not known yet': {
        'en': 'Tor: not known yet',
        'de': 'Tor: noch nicht bekannt'},
    'circuits {circuits}, streams {streams}': {
        'en': 'circuits {circuits}, streams {streams}',
        'de': 'Schaltkreise {circuits}, Streams {streams}'},
    'middle': {
        'en': 'middle',
        'de': 'Mitte'},
    'Tor does not answer: {why}': {
        'en': 'Tor does not answer: {why}',
        'de': 'Tor antwortet nicht: {why}'},
    'entry': {
        'en': 'entry',
        'de': 'Eingang'},
    'Tor: not known - {why}': {
        'en': 'Tor: not known - {why}',
        'de': 'Tor: nicht bekannt - {why}'},
    'tor {version}': {
        'en': 'tor {version}',
        'de': 'tor {version}'},
    'exit': {
        'en': 'exit',
        'de': 'Ausgang'},
    'last hop': {
        'en': 'last hop',
        'de': 'letzter Sprung'},
    'Tor status': {
        'en': 'Tor status',
        'de': 'Tor-Status'},
    "Read from tor itself (its control socket in the Tor container): nothing is asked of a service on the internet, nothing marks a request as this program's.": {
        'en': "Read from tor itself (its control socket in the Tor container): nothing is asked of a service on the internet, nothing marks a request as this program's.",
        'de': 'Von Tor selbst gelesen (sein Control-Socket im Tor-Container): Bei keinem Dienst im Internet wird etwas erfragt, nichts kennzeichnet eine Anfrage als die dieses Programms.'},
    'Circuits of tor': {
        'en': 'Circuits of tor',
        'de': 'Schaltkreise von Tor'},
    'Warnings of tor': {
        'en': 'Warnings of tor',
        'de': 'Warnungen von Tor'},
    'Read tor again': {
        'en': 'Read tor again',
        'de': 'Tor erneut lesen'},
    'New circuits': {
        'en': 'New circuits',
        'de': 'Neue Schaltkreise'},
    "Tor's own signal for new circuits (NEWNYM): connections opened from now on use new circuits; a page that is open keeps its own until it is loaded again. Tor Browser's New identity, which also restarts it, is in its view": {
        'en': "Tor's own signal for new circuits (NEWNYM): connections opened from now on use new circuits; a page that is open keeps its own until it is loaded again. Tor Browser's New identity, which also restarts it, is in its view",
        'de': 'Tors eigenes Signal für neue Schaltkreise (NEWNYM): Verbindungen, die ab jetzt geöffnet werden, nutzen neue Schaltkreise; eine geöffnete Seite behält ihren, bis sie neu geladen wird. Die Neue Identität des Tor Browsers, die ihn auch neu startet, ist in seiner Ansicht'},
    "Tor's own log lines in the log viewer": {
        'en': "Tor's own log lines in the log viewer",
        'de': 'Die eigenen Log-Zeilen von Tor im Log-Fenster'},
    'Close this window': {
        'en': 'Close this window',
        'de': 'Dieses Fenster schließen'},
    'Tor does not answer: there is nobody to ask for new circuits.': {
        'en': 'Tor does not answer: there is nobody to ask for new circuits.',
        'de': 'Tor antwortet nicht: Es ist niemand da, den man um neue Schaltkreise bitten könnte.'},
    'Asking tor for new circuits…': {
        'en': 'Asking tor for new circuits…',
        'de': 'Tor wird um neue Schaltkreise gebeten…'},
    "Its circuits (the relays per hop with their countries), tor's warnings and log, New circuits": {
        'en': "Its circuits (the relays per hop with their countries), tor's warnings and log, New circuits",
        'de': 'Seine Schaltkreise (die Relays je Sprung mit ihren Ländern), Warnungen und Log von Tor, Neue Schaltkreise'},
    'bootstrapped {percent} %': {
        'en': 'bootstrapped {percent} %',
        'de': 'zu {percent} % hochgefahren'},
    'Tor of {name}': {
        'en': 'Tor of {name}',
        'de': 'Tor von {name}'},
    'Circuit / hop': {
        'en': 'Circuit / hop',
        'de': 'Schaltkreis / Sprung'},
    'Relay': {
        'en': 'Relay',
        'de': 'Relay'},
    'Country': {
        'en': 'Country',
        'de': 'Land'},
    "tor's warnings and errors (newest last)": {
        'en': "tor's warnings and errors (newest last)",
        'de': 'Warnungen und Fehler von Tor (die neuesten zuletzt)'},
    'Bootstrap warning: {warning}': {
        'en': 'Bootstrap warning: {warning}',
        'de': 'Warnung beim Hochfahren: {warning}'},
    'Since tor started: read {read}, written {written}.': {
        'en': 'Since tor started: read {read}, written {written}.',
        'de': 'Seit dem Start von Tor: gelesen {read}, geschrieben {written}.'},
    'Click: its circuits, warnings and log. Read from tor itself, nothing is asked of a service on the internet.': {
        'en': 'Click: its circuits, warnings and log. Read from tor itself, nothing is asked of a service on the internet.',
        'de': 'Klick: seine Schaltkreise, Warnungen und das Log. Von Tor selbst gelesen, bei keinem Dienst im Internet wird etwas erfragt.'},
    '#{id}: {purpose}': {
        'en': '#{id}: {purpose}',
        'de': '#{id}: {purpose}'},
    'Tor was asked for new circuits: connections opened from now on use them; a page that is open keeps its own until it is loaded again.': {
        'en': 'Tor was asked for new circuits: connections opened from now on use them; a page that is open keeps its own until it is loaded again.',
        'de': 'Tor wurde um neue Schaltkreise gebeten: Verbindungen, die ab jetzt geöffnet werden, nutzen sie; eine geöffnete Seite behält ihren, bis sie neu geladen wird.'},
    'streams {count}': {
        'en': 'streams {count}',
        'de': 'Streams {count}'},
    'It delays them by {seconds} s (tor limits the signal).': {
        'en': 'It delays them by {seconds} s (tor limits the signal).',
        'de': 'Es verzögert sie um {seconds} s (Tor begrenzt das Signal).'},
    'Ask': {
        'en': 'Ask',
        'de': 'Fragen'},
    'Young packages': {
        'en': 'Young packages',
        'de': 'Junge Pakete'},
    'New packages': {
        'en': 'New packages',
        'de': 'Neue Pakete'},
    'Pushes': {
        'en': 'Pushes',
        'de': 'Pushes'},
    'A package version younger than the minimum age (14 days unless set otherwise)': {
        'en': 'A package version younger than the minimum age (14 days unless set otherwise)',
        'de': 'Eine Paketversion, die jünger als das Mindestalter ist (14 Tage, wenn nichts anderes eingestellt ist)'},
    'A package whose first release is new, where new names are asked about': {
        'en': 'A package whose first release is new, where new names are asked about',
        'de': 'Ein Paket, dessen erste Version neu ist, wo nach neuen Namen gefragt wird'},
    'A push or a publishing write the privacy check has warnings about': {
        'en': 'A push or a publishing write the privacy check has warnings about',
        'de': 'Ein Push oder Schreibzugriff zum Veröffentlichen, zu dem die Datenschutzprüfung Warnungen hat'},
    'You are asked, as without this setting.': {
        'en': 'You are asked, as without this setting.',
        'de': 'Sie werden gefragt, wie ohne diese Einstellung.'},
    'Passes without a question; each one is recorded.': {
        'en': 'Passes without a question; each one is recorded.',
        'de': 'Geht ohne Frage durch; jedes wird festgehalten.'},
    'Refused without a question; each one is recorded.': {
        'en': 'Refused without a question; each one is recorded.',
        'de': 'Wird ohne Frage abgelehnt; jedes wird festgehalten.'},
    'A known malicious package is never covered: its own question, as always.': {
        'en': 'A known malicious package is never covered: its own question, as always.',
        'de': 'Ein bekannt bösartiges Paket ist nie erfasst: seine eigene Frage, wie immer.'},
    'All of this kind': {
        'en': 'All of this kind',
        'de': 'Alle dieser Art'},
    'Allow all of this kind in this run': {
        'en': 'Allow all of this kind in this run',
        'de': 'Alle dieser Art in diesem Lauf erlauben'},
    'Deny all of this kind in this run': {
        'en': 'Deny all of this kind in this run',
        'de': 'Alle dieser Art in diesem Lauf ablehnen'},
    'Allow pushes to this host without asking (this project)': {
        'en': 'Allow pushes to this host without asking (this project)',
        'de': 'Pushes zu diesem Host ohne Nachfrage erlauben (dieses Projekt)'},
    'Allow pushes to {host} without asking (this project)': {
        'en': 'Allow pushes to {host} without asking (this project)',
        'de': 'Pushes zu {host} ohne Nachfrage erlauben (dieses Projekt)'},
    'Only a push or a publishing write to a named host can be allowed for its host.': {
        'en': 'Only a push or a publishing write to a named host can be allowed for its host.',
        'de': 'Nur ein Push oder ein veröffentlichender Schreibzugriff auf einen benannten Host kann für seinen Host erlaubt werden.'},
    "That host's sandbox-ai offers no answer for a host: update it.": {
        'en': "That host's sandbox-ai offers no answer for a host: update it.",
        'de': 'Das sandbox-ai dieses Hosts bietet keine Antwort für einen Host an: aktualisieren Sie es.'},
    "The administrator's policy approves at most for the run: a decision for a host cannot be kept for the project.": {
        'en': "The administrator's policy approves at most for the run: a decision for a host cannot be kept for the project.",
        'de': 'Die Richtlinie des Administrators erlaubt Antworten höchstens für den Lauf: eine Entscheidung für einen Host kann nicht für das Projekt behalten werden.'},
    'Every push and publishing write to {host} and its sub-names, now and in every later start of this project, without a question; written into the project file as --decide pushes@{host}=allow. Blocking findings, logins and the network rules hold as before.': {
        'en': 'Every push and publishing write to {host} and its sub-names, now and in every later start of this project, without a question; written into the project file as --decide pushes@{host}=allow. Blocking findings, logins and the network rules hold as before.',
        'de': 'Jeder Push und jeder veröffentlichende Schreibzugriff auf {host} und seine Unternamen, jetzt und bei jedem späteren Start dieses Projekts, ohne Frage; als --decide pushes@{host}=allow in die Projektdatei geschrieben. Blockierende Funde, Anmeldungen und die Netzwerkregeln gelten wie bisher.'},
    'Allowed for this run: every push to {host} passes without a question. Not kept for the project: {why}': {
        'en': 'Allowed for this run: every push to {host} passes without a question. Not kept for the project: {why}',
        'de': 'Für diesen Lauf erlaubt: Jeder Push zu {host} geht ohne Frage durch. Nicht für das Projekt behalten: {why}'},
    'Allowed: every push to {host} passes without a question, in this run and in every later start of this project (kept in its project file).': {
        'en': 'Allowed: every push to {host} passes without a question, in this run and in every later start of this project (kept in its project file).',
        'de': 'Erlaubt: Jeder Push zu {host} geht ohne Frage durch, in diesem Lauf und bei jedem späteren Start dieses Projekts (in der Projektdatei behalten).'},
    'pushes to {host} allowed': {
        'en': 'pushes to {host} allowed',
        'de': 'Pushes zu {host} erlaubt'},
    'pushes to {host} refused': {
        'en': 'pushes to {host} refused',
        'de': 'Pushes zu {host} abgelehnt'},
    'Allow all of this kind': {
        'en': 'Allow all of this kind',
        'de': 'Alle dieser Art erlauben'},
    'Deny all of this kind': {
        'en': 'Deny all of this kind',
        'de': 'Alle dieser Art ablehnen'},
    'Every question of this kind, now and for the rest of this run, without a question; each one is recorded. sandbox-ai approvals kinds takes it back.': {
        'en': 'Every question of this kind, now and for the rest of this run, without a question; each one is recorded. sandbox-ai approvals kinds takes it back.',
        'de': 'Jede Frage dieser Art, jetzt und für den Rest dieses Laufs, ohne Frage; jede wird festgehalten. sandbox-ai approvals kinds nimmt es zurück.'},
    'A known malicious package is always its own question.': {
        'en': 'A known malicious package is always its own question.',
        'de': 'Ein bekannt bösartiges Paket ist immer eine eigene Frage.'},
    'Only a young package version, a new package or a push with warnings is answered by kind.': {
        'en': 'Only a young package version, a new package or a push with warnings is answered by kind.',
        'de': 'Nur eine junge Paketversion, ein neues Paket oder ein Push mit Warnungen wird nach Art beantwortet.'},
    'Answered already: answer a question of its kind that is still open.': {
        'en': 'Answered already: answer a question of its kind that is still open.',
        'de': 'Schon beantwortet: Beantworten Sie eine Frage dieser Art, die noch offen ist.'},
    "That host's sandbox-ai offers no answer for a whole kind: update it.": {
        'en': "That host's sandbox-ai offers no answer for a whole kind: update it.",
        'de': 'Das sandbox-ai jenes Hosts bietet keine Antwort für eine ganze Art: aktualisieren Sie es.'},
    'Not offered by that host.': {
        'en': 'Not offered by that host.',
        'de': 'Von jenem Host nicht angeboten.'},
    "The administrator's policy approves at most once: an allow for the whole run is not given.": {
        'en': "The administrator's policy approves at most once: an allow for the whole run is not given.",
        'de': 'Die Richtlinie des Administrators erlaubt Antworten höchstens einmal: ein Erlauben für den ganzen Lauf wird nicht gegeben.'},
    'Allowed: every question of this kind in this run, the open ones and the rest of it, passes without a question.': {
        'en': 'Allowed: every question of this kind in this run, the open ones and the rest of it, passes without a question.',
        'de': 'Erlaubt: Jede Frage dieser Art in diesem Lauf, die offenen und der Rest, geht ohne Frage durch.'},
    'Refused: every question of this kind in this run, the open ones and the rest of it, is refused without a question.': {
        'en': 'Refused: every question of this kind in this run, the open ones and the rest of it, is refused without a question.',
        'de': 'Abgelehnt: Jede Frage dieser Art in diesem Lauf, die offenen und der Rest, wird ohne Frage abgelehnt.'},
    'young packages': {
        'en': 'young packages',
        'de': 'junge Pakete'},
    'new packages': {
        'en': 'new packages',
        'de': 'neue Pakete'},
    'pushes': {
        'en': 'pushes',
        'de': 'Pushes'},
    '{kind} allowed': {
        'en': '{kind} allowed',
        'de': '{kind} erlaubt'},
    '{kind} refused': {
        'en': '{kind} refused',
        'de': '{kind} abgelehnt'},
    'Decided without a question: {what}': {
        'en': 'Decided without a question: {what}',
        'de': 'Ohne Frage entschieden: {what}'},
    '{options} in the security mode {mode}: this run passes without a question what that mode would have you answer one by one. What it refuses stays refused; every pass is recorded.': {
        'en': '{options} in the security mode {mode}: this run passes without a question what that mode would have you answer one by one. What it refuses stays refused; every pass is recorded.',
        'de': '{options} im Sicherheitsmodus {mode}: Dieser Lauf lässt ohne Frage durch, was dieser Modus einzeln von Ihnen beantworten ließe. Was er verweigert, bleibt verweigert; jeder Durchlass wird festgehalten.'},
    '{state}, decided at its start: {what}': {
        'en': '{state}, decided at its start: {what}',
        'de': '{state}, beim Start entschieden: {what}'},
    'DNS blocklists': {
        'en': 'DNS blocklists',
        'de': 'DNS-Sperrlisten'},
    'List': {
        'en': 'List',
        'de': 'Liste'},
    'Last synced': {
        'en': 'Last synced',
        'de': 'Zuletzt geladen'},
    'Asked by': {
        'en': 'Asked by',
        'de': 'Gefragt von'},
    'Times': {
        'en': 'Times',
        'de': 'Anzahl'},
    'Last': {
        'en': 'Last',
        'de': 'Zuletzt'},
    '{total} refusals of {names} names: {lists}': {
        'en': '{total} refusals of {names} names: {lists}',
        'de': '{total} Abweisungen von {names} Namen: {lists}'},
    '{total} refusals of {names} names ({lists})': {
        'en': '{total} refusals of {names} names ({lists})',
        'de': '{total} Abweisungen von {names} Namen ({lists})'},
    'up to date': {
        'en': 'up to date',
        'de': 'aktuell'},
    '{count} addresses': {
        'en': '{count} addresses',
        'de': '{count} Adressen'},
    'From {source} · licence {license}': {
        'en': 'From {source} · licence {license}',
        'de': 'Von {source} · Lizenz {license}'},
    'No name was refused by a DNS blocklist in this run.': {
        'en': 'No name was refused by a DNS blocklist in this run.',
        'de': 'In diesem Lauf wurde kein Name von einer DNS-Sperrliste abgewiesen.'},
    '{lists} lists ticked, {names} names in the copies here': {
        'en': '{lists} lists ticked, {names} names in the copies here',
        'de': '{lists} Listen angehakt, {names} Namen in den Kopien hier'},
    'every project': {
        'en': 'every project',
        'de': 'jedes Projekt'},
    'Allowed: {names}. It applies from the next start on.': {
        'en': 'Allowed: {names}. It applies from the next start on.',
        'de': 'Erlaubt: {names}. Es gilt ab dem nächsten Start.'},
    'not synced': {
        'en': 'not synced',
        'de': 'nicht geladen'},
    'damaged: sync it again': {
        'en': 'damaged: sync it again',
        'de': 'beschädigt: laden Sie sie neu'},
    'Recommended': {
        'en': 'Recommended',
        'de': 'Empfohlen'},
    'A list of addresses: a connection to one of them is refused.': {
        'en': 'A list of addresses: a connection to one of them is refused.',
        'de': 'Eine Liste von Adressen: Eine Verbindung zu einer davon wird abgewiesen.'},
    'Excludes the other lists of its group: one at a time.': {
        'en': 'Excludes the other lists of its group: one at a time.',
        'de': 'Schließt die anderen Listen ihrer Gruppe aus: immer nur eine.'},
    'Read the lists, their copies, the hits and your exceptions again': {
        'en': 'Read the lists, their copies, the hits and your exceptions again',
        'de': 'Die Listen, ihre Kopien, die Treffer und Ihre Ausnahmen neu lesen'},
    'Tick the recommended lists in one click (sandbox-ai dns-lists enable --recommended); they are downloaded with Sync now': {
        'en': 'Tick the recommended lists in one click (sandbox-ai dns-lists enable --recommended); they are downloaded with Sync now',
        'de': 'Die empfohlenen Listen mit einem Klick anhaken (sandbox-ai dns-lists enable --recommended); sie werden mit Jetzt laden heruntergeladen'},
    'Sync now': {
        'en': 'Sync now',
        'de': 'Jetzt laden'},
    'Download the ticked lists, one after the other, where they are used (sandbox-ai dns-lists sync); a big list takes minutes': {
        'en': 'Download the ticked lists, one after the other, where they are used (sandbox-ai dns-lists sync); a big list takes minutes',
        'de': 'Die angehakten Listen nacheinander dort herunterladen, wo sie benutzt werden (sandbox-ai dns-lists sync); eine große Liste braucht Minuten'},
    'Sync this list': {
        'en': 'Sync this list',
        'de': 'Diese Liste laden'},
    'Download only the list chosen below': {
        'en': 'Download only the list chosen below',
        'de': 'Nur die unten gewählte Liste herunterladen'},
    'Mute announcements of this list': {
        'en': 'Mute announcements of this list',
        'de': 'Meldungen dieser Liste ausschalten'},
    'A name on the chosen list is recorded as before, but no popup tells it (sandbox-ai dns-lists mute)': {
        'en': 'A name on the chosen list is recorded as before, but no popup tells it (sandbox-ai dns-lists mute)',
        'de': 'Ein Name auf der gewählten Liste wird wie bisher verzeichnet, aber kein Hinweis meldet ihn (sandbox-ai dns-lists mute)'},
    'What is ticked': {
        'en': 'What is ticked',
        'de': 'Was angehakt ist'},
    'Tick the lists you want: every start then refuses a name on them (and the names below it) and says so. Sync now downloads them here, on this machine. A name you trust can be allowed below.': {
        'en': 'Tick the lists you want: every start then refuses a name on them (and the names below it) and says so. Sync now downloads them here, on this machine. A name you trust can be allowed below.',
        'de': 'Haken Sie die gewünschten Listen an: Jeder Start weist dann einen Namen auf ihnen (und die Namen darunter) ab und sagt es. Jetzt laden lädt sie hier herunter, auf diesem Rechner. Einem Namen, dem Sie vertrauen, können Sie unten eine Ausnahme geben.'},
    'Hits': {
        'en': 'Hits',
        'de': 'Treffer'},
    'Exceptions': {
        'en': 'Exceptions',
        'de': 'Ausnahmen'},
    'A run with a name that a ticked list refused (sandbox-ai dns-lists hits RUN)': {
        'en': 'A run with a name that a ticked list refused (sandbox-ai dns-lists hits RUN)',
        'de': 'Ein Lauf mit einem Namen, den eine angehakte Liste abgewiesen hat (sandbox-ai dns-lists hits RUN)'},
    'Allow this name…': {
        'en': 'Allow this name…',
        'de': 'Diesen Namen erlauben…'},
    'Let the chosen name pass whatever a list says: opens the exceptions with it': {
        'en': 'Let the chosen name pass whatever a list says: opens the exceptions with it',
        'de': 'Den gewählten Namen durchlassen, was auch eine Liste sagt: öffnet die Ausnahmen mit ihm'},
    'Copy the name': {
        'en': 'Copy the name',
        'de': 'Den Namen kopieren'},
    'Copy the chosen name': {
        'en': 'Copy the chosen name',
        'de': 'Den gewählten Namen kopieren'},
    'Mute announcements of its list': {
        'en': 'Mute announcements of its list',
        'de': 'Meldungen seiner Liste ausschalten'},
    'The list of the chosen name no longer pops up; its hits are still recorded (sandbox-ai dns-lists mute)': {
        'en': 'The list of the chosen name no longer pops up; its hits are still recorded (sandbox-ai dns-lists mute)',
        'de': 'Die Liste des gewählten Namens meldet sich nicht mehr; ihre Treffer werden weiter verzeichnet (sandbox-ai dns-lists mute)'},
    'Hits of the run': {
        'en': 'Hits of the run',
        'de': 'Treffer des Laufs'},
    'Names refused by a DNS blocklist': {
        'en': 'Names refused by a DNS blocklist',
        'de': 'Von einer DNS-Sperrliste abgewiesene Namen'},
    'Name to allow': {
        'en': 'Name to allow',
        'de': 'Zu erlaubender Name'},
    'a name, e.g. ads.example.org': {
        'en': 'a name, e.g. ads.example.org',
        'de': 'ein Name, z. B. ads.example.org'},
    'Where it passes': {
        'en': 'Where it passes',
        'de': 'Wo er durchgelassen wird'},
    'in every project': {
        'en': 'in every project',
        'de': 'in jedem Projekt'},
    'in one project:': {
        'en': 'in one project:',
        'de': 'in einem Projekt:'},
    "the project's folder, e.g. /home/me/project": {
        'en': "the project's folder, e.g. /home/me/project",
        'de': 'der Ordner des Projekts, z. B. /home/me/project'},
    'The name, and the names below it, pass in every run of the project(s), whatever a list says (sandbox-ai dns-lists allow); asked first': {
        'en': 'The name, and the names below it, pass in every run of the project(s), whatever a list says (sandbox-ai dns-lists allow); asked first',
        'de': 'Der Name und die Namen darunter werden in jedem Lauf des Projekts (der Projekte) durchgelassen, was auch eine Liste sagt (sandbox-ai dns-lists allow); es wird vorher gefragt'},
    'Take the chosen exceptions back: the lists refuse the names again (sandbox-ai dns-lists forget)': {
        'en': 'Take the chosen exceptions back: the lists refuse the names again (sandbox-ai dns-lists forget)',
        'de': 'Die gewählten Ausnahmen zurücknehmen: Die Listen weisen die Namen wieder ab (sandbox-ai dns-lists forget)'},
    'Exceptions status': {
        'en': 'Exceptions status',
        'de': 'Status der Ausnahmen'},
    'Your exceptions': {
        'en': 'Your exceptions',
        'de': 'Ihre Ausnahmen'},
    'Reading the DNS blocklists…': {
        'en': 'Reading the DNS blocklists…',
        'de': 'DNS-Sperrlisten werden gelesen…'},
    'Reading the DNS blocklists of {host}…': {
        'en': 'Reading the DNS blocklists of {host}…',
        'de': 'DNS-Sperrlisten von {host} werden gelesen…'},
    'Choose an exception first.': {
        'en': 'Choose an exception first.',
        'de': 'Wählen Sie zuerst eine Ausnahme.'},
    'Unticking…': {
        'en': 'Unticking…',
        'de': 'Haken werden entfernt…'},
    'Ticking the recommended lists…': {
        'en': 'Ticking the recommended lists…',
        'de': 'Die empfohlenen Listen werden angehakt…'},
    'Syncing the DNS blocklists…': {
        'en': 'Syncing the DNS blocklists…',
        'de': 'DNS-Sperrlisten werden geladen…'},
    'Synced {count} lists, {names} names.': {
        'en': 'Synced {count} lists, {names} names.',
        'de': '{count} Listen geladen, {names} Namen.'},
    'Choose where {name} passes, then press Allow….': {
        'en': 'Choose where {name} passes, then press Allow….',
        'de': 'Wählen Sie, wo {name} durchgelassen wird, und drücken Sie dann Erlauben….'},
    'Exceptions: {count}': {
        'en': 'Exceptions: {count}',
        'de': 'Ausnahmen: {count}'},
    'No exception: every ticked list refuses its names.': {
        'en': 'No exception: every ticked list refuses its names.',
        'de': 'Keine Ausnahme: Jede angehakte Liste weist ihre Namen ab.'},
    'in every run of the project {project}': {
        'en': 'in every run of the project {project}',
        'de': 'in jedem Lauf des Projekts {project}'},
    'in every run of every project': {
        'en': 'in every run of every project',
        'de': 'in jedem Lauf jedes Projekts'},
    'old: synced {ago}': {
        'en': 'old: synced {ago}',
        'de': 'alt: geladen {ago}'},
    'old': {
        'en': 'old',
        'de': 'alt'},
    'Asked for most: {names}': {
        'en': 'Asked for most: {names}',
        'de': 'Am häufigsten gefragt: {names}'},
    'This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no DNS blocklists yet; update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat noch keine DNS-Sperrlisten; aktualisieren Sie es mit: sandbox-ai update'},
    'Cannot read the DNS blocklists: {error}': {
        'en': 'Cannot read the DNS blocklists: {error}',
        'de': 'Die DNS-Sperrlisten lassen sich nicht lesen: {error}'},
    'No list is ticked: no name is refused. Recommended ticks a good start.': {
        'en': 'No list is ticked: no name is refused. Recommended ticks a good start.',
        'de': 'Keine Liste ist angehakt: Kein Name wird abgewiesen. Empfohlen hakt einen guten Anfang an.'},
    '{count} not synced yet: press Sync now; until then nothing is refused by them': {
        'en': '{count} not synced yet: press Sync now; until then nothing is refused by them',
        'de': '{count} noch nicht geladen: Drücken Sie Jetzt laden; bis dahin weisen sie nichts ab'},
    'Tick a list first.': {
        'en': 'Tick a list first.',
        'de': 'Haken Sie zuerst eine Liste an.'},
    'Choose a list first.': {
        'en': 'Choose a list first.',
        'de': 'Wählen Sie zuerst eine Liste.'},
    'The lists are not read yet.': {
        'en': 'The lists are not read yet.',
        'de': 'Die Listen sind noch nicht gelesen.'},
    'Announce this list again': {
        'en': 'Announce this list again',
        'de': 'Meldungen dieser Liste wieder einschalten'},
    'Choose a name first.': {
        'en': 'Choose a name first.',
        'de': 'Wählen Sie zuerst einen Namen.'},
    'Announce its list again': {
        'en': 'Announce its list again',
        'de': 'Meldungen seiner Liste wieder einschalten'},
    'Type the name to allow first.': {
        'en': 'Type the name to allow first.',
        'de': 'Geben Sie zuerst den Namen ein, den Sie erlauben wollen.'},
    'Ticking…': {
        'en': 'Ticking…',
        'de': 'Haken wird gesetzt…'},
    'Not changed: {error}': {
        'en': 'Not changed: {error}',
        'de': 'Nicht geändert: {error}'},
    '{new} replaces {old}: only one of its group at a time': {
        'en': '{new} replaces {old}: only one of its group at a time',
        'de': '{new} ersetzt {old}: immer nur eine aus ihrer Gruppe'},
    'The recommended lists are ticked. Sync now downloads them.': {
        'en': 'The recommended lists are ticked. Sync now downloads them.',
        'de': 'Die empfohlenen Listen sind angehakt. Jetzt laden lädt sie herunter.'},
    'A sync is running already.': {
        'en': 'A sync is running already.',
        'de': 'Es läuft schon ein Laden.'},
    'Not synced: {error}': {
        'en': 'Not synced: {error}',
        'de': 'Nicht geladen: {error}'},
    '{name}: not synced: {error}': {
        'en': '{name}: not synced: {error}',
        'de': '{name}: nicht geladen: {error}'},
    '{name}: its hits are recorded, but no popup tells them.': {
        'en': '{name}: its hits are recorded, but no popup tells them.',
        'de': '{name}: Ihre Treffer werden verzeichnet, aber kein Hinweis meldet sie.'},
    '{name}: its hits are announced again.': {
        'en': '{name}: its hits are announced again.',
        'de': '{name}: Ihre Treffer werden wieder gemeldet.'},
    '{run}: {names} names, last {last}': {
        'en': '{run}: {names} names, last {last}',
        'de': '{run}: {names} Namen, zuletzt {last}'},
    'Cannot read the runs with hits: {error}': {
        'en': 'Cannot read the runs with hits: {error}',
        'de': 'Die Läufe mit Treffern lassen sich nicht lesen: {error}'},
    'Cannot read the hits of {run}: {error}': {
        'en': 'Cannot read the hits of {run}: {error}',
        'de': 'Die Treffer von {run} lassen sich nicht lesen: {error}'},
    'Cannot read your exceptions: {error}': {
        'en': 'Cannot read your exceptions: {error}',
        'de': 'Ihre Ausnahmen lassen sich nicht lesen: {error}'},
    'Not allowed: {error}': {
        'en': 'Not allowed: {error}',
        'de': 'Nicht erlaubt: {error}'},
    'Not taken back: {error}': {
        'en': 'Not taken back: {error}',
        'de': 'Nicht zurückgenommen: {error}'},
    '{count} copies are old: Sync now': {
        'en': '{count} copies are old: Sync now',
        'de': '{count} Kopien sind alt: Jetzt laden'},
    "Type the project's folder first.": {
        'en': "Type the project's folder first.",
        'de': 'Geben Sie zuerst den Ordner des Projekts ein.'},
    'Ticked. Sync now downloads it: until then nothing is refused by it.': {
        'en': 'Ticked. Sync now downloads it: until then nothing is refused by it.',
        'de': 'Angehakt. Jetzt laden lädt sie herunter: Bis dahin weist sie nichts ab.'},
    'Syncing {name} ({number} of {total})…': {
        'en': 'Syncing {name} ({number} of {total})…',
        'de': '{name} wird geladen ({number} von {total})…'},
    'No run asked for a name on a ticked list yet.': {
        'en': 'No run asked for a name on a ticked list yet.',
        'de': 'Noch kein Lauf hat nach einem Namen auf einer angehakten Liste gefragt.'},
    'Allow {names} {where}, whatever a DNS blocklist says? The name and the names below it then reach their servers; a name on a list is on it for a reason you may not know.': {
        'en': 'Allow {names} {where}, whatever a DNS blocklist says? The name and the names below it then reach their servers; a name on a list is on it for a reason you may not know.',
        'de': 'Soll {names} {where} erlaubt werden, was auch eine DNS-Sperrliste sagt? Der Name und die Namen darunter erreichen dann ihre Server; ein Name auf einer Liste steht dort aus einem Grund, den Sie vielleicht nicht kennen.'},
    'Copy the id': {
        'en': 'Copy the id',
        'de': 'Die Kennung kopieren'},
    'None of these': {
        'en': 'None of these',
        'de': 'Keine davon'},
    'Untick this list': {
        'en': 'Untick this list',
        'de': 'Haken dieser Liste entfernen'},
    'Tick this list': {
        'en': 'Tick this list',
        'de': 'Diese Liste anhaken'},
    'Untick every list of this group': {
        'en': 'Untick every list of this group',
        'de': 'Den Haken jeder Liste dieser Gruppe entfernen'},
    '{name} is on the list {list} ({category}); {asker} asked for it {count} times.': {
        'en': '{name} is on the list {list} ({category}); {asker} asked for it {count} times.',
        'de': '{name} steht auf der Liste {list} ({category}); {asker} hat {count}-mal danach gefragt.'},
    'First {first}, last {last}': {
        'en': 'First {first}, last {last}',
        'de': 'Zuerst {first}, zuletzt {last}'},
    'Through: {via}': {
        'en': 'Through: {via}',
        'de': 'Über: {via}'},
    'name on a DNS blocklist': {
        'en': 'name on a DNS blocklist',
        'de': 'Name auf einer DNS-Sperrliste'},
    '{count} refusals by a DNS blocklist ({target}) in the last minute': {
        'en': '{count} refusals by a DNS blocklist ({target}) in the last minute',
        'de': '{count} Abweisungen durch eine DNS-Sperrliste ({target}) in der letzten Minute'},
    'names refused': {
        'en': 'names refused',
        'de': 'abgewiesene Namen'},
    'DNS blocklists: {run}': {
        'en': 'DNS blocklists: {run}',
        'de': 'DNS-Sperrlisten: {run}'},
    'Show the names…': {
        'en': 'Show the names…',
        'de': 'Die Namen anzeigen…'},
    'Right-click: the names, one by one. Settings of the lists: Activity › DNS blocklists.': {
        'en': 'Right-click: the names, one by one. Settings of the lists: Activity › DNS blocklists.',
        'de': 'Rechtsklick: die Namen, einzeln. Die Listen einstellen: Aktivität › DNS-Sperrlisten.'},
    'tab|DNS blocklists': {
        'en': 'tab|DNS blocklists',
        'de': 'DNS-Sperrlisten'},
    'for new shells (the agent can read it)': {
        'en': 'for new shells (the agent can read it)',
        'de': 'für neue Shells (der Agent kann ihn lesen)'},
    'Variable {name} (the secret {secret})': {
        'en': 'Variable {name} (the secret {secret})',
        'de': 'Variable {name} (das Geheimnis {secret})'},
    'A variable goes from the new shells only: a shell that has it keeps it until it ends, and the logs go on redacting its value.': {
        'en': 'A variable goes from the new shells only: a shell that has it keeps it until it ends, and the logs go on redacting its value.',
        'de': 'Eine Variable verschwindet nur aus den neuen Shells: eine Shell, die sie hat, behält sie bis zu ihrem Ende, und die Logs schwärzen ihren Wert weiter.'},
    'Not removed: {error}': {
        'en': 'Not removed: {error}',
        'de': 'Nicht entfernt: {error}'},
    'The value must be one line of 1-8192 characters, without control characters (a tab, for one).': {
        'en': 'The value must be one line of 1-8192 characters, without control characters (a tab, for one).',
        'de': 'Der Wert muss eine Zeile von 1 bis 8192 Zeichen sein, ohne Steuerzeichen (zum Beispiel einen Tabulator).'},
    'column|Ended': {
        'en': 'column|Ended',
        'de': 'Beendet'},
    'Search name, session, folder…': {
        'en': 'Search name, session, folder…',
        'de': 'Name, Sitzung, Ordner suchen…'},
    'Search the starts': {
        'en': 'Search the starts',
        'de': 'Starts durchsuchen'},
    'Only the starts whose name, session, run id, project or workspace folder hold this text (every word of it; capitals and accents do not matter; {shortcut}; Escape empties it)': {
        'en': 'Only the starts whose name, session, run id, project or workspace folder hold this text (every word of it; capitals and accents do not matter; {shortcut}; Escape empties it)',
        'de': 'Nur die Starts, deren Name, Sitzung, Lauf-ID, Projekt oder Arbeitsordner diesen Text enthalten (jedes Wort davon; Groß- und Kleinschreibung und Akzente spielen keine Rolle; {shortcut}; Escape leert das Feld)'},
    'Answered {when}': {
        'en': 'Answered {when}',
        'de': 'Beantwortet {when}'},
    'The sandbox of this answer has ended: it is listed to be read, and nothing can be changed any more. What was allowed always is under Inspection › Remembered.': {
        'en': 'The sandbox of this answer has ended: it is listed to be read, and nothing can be changed any more. What was allowed always is under Inspection › Remembered.',
        'de': 'Die Sandbox dieser Antwort ist beendet: sie steht nur zum Nachlesen da, und nichts lässt sich mehr ändern. Was immer erlaubt wurde, steht unter Inspektion › Gemerkt.'},
    'sandbox ended': {
        'en': 'sandbox ended',
        'de': 'Sandbox beendet'},
    'In the sandbox: {path}': {
        'en': 'In the sandbox: {path}',
        'de': 'In der Sandbox: {path}'},
    "The sandbox's process is in {path}, which is no folder of its workspaces: this is the workspace's folder instead.": {
        'en': "The sandbox's process is in {path}, which is no folder of its workspaces: this is the workspace's folder instead.",
        'de': 'Der Prozess der Sandbox ist in {path}, das kein Ordner ihrer Arbeitsordner ist: stattdessen ist dies der Arbeitsordner.'},
    "The sandbox's process is in {path}, whose folder is not here (any more): this is the workspace's folder instead.": {
        'en': "The sandbox's process is in {path}, whose folder is not here (any more): this is the workspace's folder instead.",
        'de': 'Der Prozess der Sandbox ist in {path}, dessen Ordner es hier nicht (mehr) gibt: stattdessen ist dies der Arbeitsordner.'},
    "The sandbox's folder could not be read: this is the workspace's folder instead.": {
        'en': "The sandbox's folder could not be read: this is the workspace's folder instead.",
        'de': 'Der Ordner der Sandbox ließ sich nicht lesen: stattdessen ist dies der Arbeitsordner.'},
    'No workspace folder is known: this is your home folder.': {
        'en': 'No workspace folder is known: this is your home folder.',
        'de': 'Es ist kein Arbeitsordner bekannt: dies ist Ihr Home-Ordner.'},
    '{host}: Host shell (not sandboxed): {path}': {
        'en': '{host}: Host shell (not sandboxed): {path}',
        'de': '{host}: Shell auf dem Host (nicht in der Sandbox): {path}'},
    '{host}: Host shell: {name}': {
        'en': '{host}: Host shell: {name}',
        'de': '{host}: Host-Shell: {name}'},
    "This shell runs on the host, outside the sandbox: it has all your rights, and nothing of the sandbox's rules holds in it.": {
        'en': "This shell runs on the host, outside the sandbox: it has all your rights, and nothing of the sandbox's rules holds in it.",
        'de': 'Diese Shell läuft auf dem Host, außerhalb der Sandbox: Sie hat alle Ihre Rechte, und keine Regel der Sandbox gilt in ihr.'},
    'Session HOST Shell': {
        'en': 'Session HOST Shell',
        'de': 'Session HOST Shell'},
    'Close the shell': {
        'en': 'Close the shell',
        'de': 'Shell schließen'},
    'No shell opened: {error}': {
        'en': 'No shell opened: {error}',
        'de': 'Keine Shell geöffnet: {error}'},
    '{title}\nIt runs on this computer, outside the sandbox, with all your rights. Double click: its own window.': {
        'en': '{title}\nIt runs on this computer, outside the sandbox, with all your rights. Double click: its own window.',
        'de': '{title}\nSie läuft auf diesem Computer, außerhalb der Sandbox, mit all Ihren Rechten. Doppelklick: eigenes Fenster.'},
    '{title}\nIt runs on {host}, outside the sandbox, with all your rights. Double click: its own window.': {
        'en': '{title}\nIt runs on {host}, outside the sandbox, with all your rights. Double click: its own window.',
        'de': '{title}\nSie läuft auf {host}, außerhalb der Sandbox, mit all Ihren Rechten. Doppelklick: eigenes Fenster.'},
    'All findings': {
        'en': 'All findings',
        'de': 'Alle Funde'},
    'As Check, and ask the registries and osv.dev about each package (asked first: they learn the names and versions)': {
        'en': 'As Check, and ask the registries and osv.dev about each package (asked first: they learn the names and versions)',
        'de': 'Wie Prüfen, und zusätzlich die Registries und osv.dev zu jedem Paket fragen (vorher gefragt: sie erfahren Namen und Versionen)'},
    'Blocking only': {
        'en': 'Blocking only',
        'de': 'Nur Sperrende'},
    'CI action not pinned': {
        'en': 'CI action not pinned',
        'de': 'CI-Action nicht festgelegt'},
    'CI pipes a download into a shell': {
        'en': 'CI pipes a download into a shell',
        'de': 'CI leitet einen Download in eine Shell'},
    'CI: pull_request_target checks out the PR': {
        'en': 'CI: pull_request_target checks out the PR',
        'de': 'CI: pull_request_target holt den PR-Code'},
    'offline copy': {
        'en': 'offline copy',
        'de': 'Offline-Kopie'},
    'CI: write-all permissions': {
        'en': 'CI: write-all permissions',
        'de': 'CI: write-all-Rechte'},
    'Check online': {
        'en': 'Check online',
        'de': 'Online prüfen'},
    'Check online…': {
        'en': 'Check online…',
        'de': 'Online prüfen…'},
    'Checked': {
        'en': 'Checked',
        'de': 'Geprüft'},
    'Choose a finding to see why it matters and how to fix it.': {
        'en': 'Choose a finding to see why it matters and how to fix it.',
        'de': 'Wählen Sie einen Fund, um zu sehen, warum er zählt und wie er behoben wird.'},
    'Copied {count} findings.': {
        'en': 'Copied {count} findings.',
        'de': '{count} Funde kopiert.'},
    'Ecosystem': {
        'en': 'Ecosystem',
        'de': 'Ökosystem'},
    'Export the findings': {
        'en': 'Export the findings',
        'de': 'Funde exportieren'},
    'Files read:': {
        'en': 'Files read:',
        'de': 'Gelesene Dateien:'},
    'Fix': {
        'en': 'Fix',
        'de': 'Behebung'},
    'No finding is shown': {
        'en': 'No finding is shown',
        'de': 'Kein Fund wird angezeigt'},
    'No finding is shown: check the project first': {
        'en': 'No finding is shown: check the project first',
        'de': 'Kein Fund wird angezeigt: Prüfen Sie zuerst das Projekt'},
    'No lockfile, manifest or CI file found in the project.': {
        'en': 'No lockfile, manifest or CI file found in the project.',
        'de': 'Im Projekt wurde keine Lock-, Manifest- oder CI-Datei gefunden.'},
    'No project chosen: open a project to check its supply chain.': {
        'en': 'No project chosen: open a project to check its supply chain.',
        'de': 'Kein Projekt gewählt: Öffnen Sie ein Projekt, um seine Lieferkette zu prüfen.'},
    'Notes only': {
        'en': 'Notes only',
        'de': 'Nur Hinweise'},
    'Notes:': {
        'en': 'Notes:',
        'de': 'Hinweise:'},
    'Nothing found: no risky package or CI step.': {
        'en': 'Nothing found: no risky package or CI step.',
        'de': 'Nichts gefunden: kein riskantes Paket und kein riskanter CI-Schritt.'},
    'Open a project first': {
        'en': 'Open a project first',
        'de': 'Öffnen Sie zuerst ein Projekt'},
    'Package': {
        'en': 'Package',
        'de': 'Paket'},
    'Package names and versions of {path} are sent to their registries (npm, PyPI, crates.io, the Go proxy) and to osv.dev, to ask about young releases and known vulnerabilities. They learn what the project uses. Nothing else leaves the host.': {
        'en': 'Package names and versions of {path} are sent to their registries (npm, PyPI, crates.io, the Go proxy) and to osv.dev, to ask about young releases and known vulnerabilities. They learn what the project uses. Nothing else leaves the host.',
        'de': 'Paketnamen und -versionen von {path} werden an ihre Registries (npm, PyPI, crates.io, den Go-Proxy) und an osv.dev gesendet, um nach jungen Releases und bekannten Schwachstellen zu fragen. Sie erfahren, was das Projekt verwendet. Sonst verlässt nichts den Host.'},
    'Packages': {
        'en': 'Packages',
        'de': 'Pakete'},
    'Project checked': {
        'en': 'Project checked',
        'de': 'Geprüftes Projekt'},
    'Project: {path}': {
        'en': 'Project: {path}',
        'de': 'Projekt: {path}'},
    'Project: {path} on {host}': {
        'en': 'Project: {path} on {host}',
        'de': 'Projekt: {path} auf {host}'},
    "Read the project's lockfiles, manifests and CI files (offline: nothing is sent anywhere)": {
        'en': "Read the project's lockfiles, manifests and CI files (offline: nothing is sent anywhere)",
        'de': 'Lock-Dateien, Manifeste und CI-Dateien des Projekts lesen (offline: nichts wird irgendwohin gesendet)'},
    "Reads the project's lockfiles and CI files for risky packages. Offline, no file leaves the host.": {
        'en': "Reads the project's lockfiles and CI files for risky packages. Offline, no file leaves the host.",
        'de': 'Liest die Lock- und CI-Dateien des Projekts auf riskante Pakete. Offline verlässt keine Datei den Host.'},
    'Show findings': {
        'en': 'Show findings',
        'de': 'Funde anzeigen'},
    'Show:': {
        'en': 'Show:',
        'de': 'Zeigen:'},
    'Summary': {
        'en': 'Summary',
        'de': 'Zusammenfassung'},
    'Supply chain': {
        'en': 'Supply chain',
        'de': 'Lieferkette'},
    'Supply chain findings': {
        'en': 'Supply chain findings',
        'de': 'Funde der Lieferkette'},
    'Supply chain…': {
        'en': 'Supply chain…',
        'de': 'Lieferkette…'},
    'The check runs on {host}: the requests come from there.': {
        'en': 'The check runs on {host}: the requests come from there.',
        'de': 'Die Prüfung läuft auf {host}: die Anfragen kommen von dort.'},
    'The findings shown, as a text file': {
        'en': 'The findings shown, as a text file',
        'de': 'Die angezeigten Funde als Textdatei'},
    'The findings shown, as text, to the clipboard': {
        'en': 'The findings shown, as text, to the clipboard',
        'de': 'Die angezeigten Funde als Text in die Zwischenablage'},
    "The project's folder in the File manager": {
        'en': "The project's folder in the File manager",
        'de': 'Der Ordner des Projekts im Dateimanager'},
    "The project's lockfiles and CI files checked for risky packages, on the project's host": {
        'en': "The project's lockfiles and CI files checked for risky packages, on the project's host",
        'de': 'Die Lock- und CI-Dateien des Projekts, auf riskante Pakete geprüft, auf dem Host des Projekts'},
    'This sandbox-ai has no supply-chain check: it needs sandbox-ai {version} or newer (sandbox-ai update).': {
        'en': 'This sandbox-ai has no supply-chain check: it needs sandbox-ai {version} or newer (sandbox-ai update).',
        'de': 'Dieses sandbox-ai hat keine Lieferketten-Prüfung: es braucht sandbox-ai {version} oder neuer (sandbox-ai update).'},
    'Warnings only': {
        'en': 'Warnings only',
        'de': 'Nur Warnungen'},
    'install script': {
        'en': 'install script',
        'de': 'Installationsskript'},
    'installed from a URL': {
        'en': 'installed from a URL',
        'de': 'von einer URL installiert'},
    'known vulnerability': {
        'en': 'known vulnerability',
        'de': 'bekannte Schwachstelle'},
    'malicious package': {
        'en': 'malicious package',
        'de': 'bösartiges Paket'},
    'new package': {
        'en': 'new package',
        'de': 'neues Paket'},
    'no checksum': {
        'en': 'no checksum',
        'de': 'keine Prüfsumme'},
    'no lockfile': {
        'en': 'no lockfile',
        'de': 'keine Lock-Datei'},
    'not pinned': {
        'en': 'not pinned',
        'de': 'nicht festgelegt'},
    'offline: nothing left this host': {
        'en': 'offline: nothing left this host',
        'de': 'offline: nichts hat diesen Host verlassen'},
    'online: registries and osv.dev asked': {
        'en': 'online: registries and osv.dev asked',
        'de': 'online: Registries und osv.dev wurden gefragt'},
    'severity|Block': {
        'en': 'severity|Block',
        'de': 'Sperre'},
    'severity|Note': {
        'en': 'severity|Note',
        'de': 'Hinweis'},
    'severity|Warning': {
        'en': 'severity|Warning',
        'de': 'Warnung'},
    'the list is cut at {count} findings': {
        'en': 'the list is cut at {count} findings',
        'de': 'die Liste endet bei {count} Funden'},
    'young release': {
        'en': 'young release',
        'de': 'junges Release'},
    '{block} blocking, {warn} warnings, {note} notes in {packages} packages of {files} files': {
        'en': '{block} blocking, {warn} warnings, {note} notes in {packages} packages of {files} files',
        'de': '{block} sperrend, {warn} Warnungen, {note} Hinweise in {packages} Paketen aus {files} Dateien'},
    '{count} findings exported to {path}': {
        'en': '{count} findings exported to {path}',
        'de': '{count} Funde nach {path} exportiert'},
    '{count} findings. Choose one to see why and how to fix it.': {
        'en': '{count} findings. Choose one to see why and how to fix it.',
        'de': '{count} Funde. Wählen Sie einen, um zu sehen, warum und wie er behoben wird.'},
    '{shown} of {count} listed': {
        'en': '{shown} of {count} listed',
        'de': '{shown} von {count} aufgeführt'},
    'Copied: {name}': {
        'en': 'Copied: {name}',
        'de': 'Kopiert: {name}'},
    'Cloud provider': {
        'en': 'Cloud provider',
        'de': 'Cloud-Anbieter'},
    'none: another server (kind and URL below)': {
        'en': 'none: another server (kind and URL below)',
        'de': 'keiner: ein anderer Server (Art und URL unten)'},
    'API': {
        'en': 'API',
        'de': 'API'},
    'What each agent can do at this provider': {
        'en': 'What each agent can do at this provider',
        'de': 'Was jeder Agent bei diesem Anbieter kann'},
    'Reading what {provider} offers…': {
        'en': 'Reading what {provider} offers…',
        'de': 'Das Angebot von {provider} wird gelesen…'},
    'This sandbox-ai does not know the provider {name}.': {
        'en': 'This sandbox-ai does not know the provider {name}.',
        'de': 'Dieses sandbox-ai kennt den Anbieter {name} nicht.'},
    'Documentation: {url}': {
        'en': 'Documentation: {url}',
        'de': 'Dokumentation: {url}'},
    'Wait until what {provider} offers is read.': {
        'en': 'Wait until what {provider} offers is read.',
        'de': 'Warten Sie, bis das Angebot von {provider} gelesen ist.'},
    'Not a chat model: it takes no chat completions, so no agent can use it.': {
        'en': 'Not a chat model: it takes no chat completions, so no agent can use it.',
        'de': 'Kein Chat-Modell: Es nimmt keine Chat-Completions an, deshalb kann kein Agent es nutzen.'},
    'No tool calling: the agents work through tool calls, so this model does little in them.': {
        'en': 'No tool calling: the agents work through tool calls, so this model does little in them.',
        'de': 'Kein Tool-Aufruf: Die Agenten arbeiten über Tool-Aufrufe, deshalb leistet dieses Modell in ihnen wenig.'},
    'works|ok': {
        'en': 'works|ok',
        'de': 'ok'},
    'works|note': {
        'en': 'works|note',
        'de': 'mit Hinweis'},
    'works|cannot': {
        'en': 'works|cannot',
        'de': 'kann nicht'},
    'Chat Completions': {
        'en': 'Chat Completions',
        'de': 'Chat Completions'},
    'Responses': {
        'en': 'Responses',
        'de': 'Responses'},
    'Messages': {
        'en': 'Messages',
        'de': 'Messages'},
    'Abilities': {
        'en': 'Abilities',
        'de': 'Fähigkeiten'},
    'Max output': {
        'en': 'Max output',
        'de': 'Max. Ausgabe'},
    'USD per M tokens (in / out)': {
        'en': 'USD per M tokens (in / out)',
        'de': 'USD je Mio. Tokens (ein / aus)'},
    'tools': {
        'en': 'tools',
        'de': 'Tools'},
    'no chat': {
        'en': 'no chat',
        'de': 'kein Chat'},
    "{provider}: the credits are used up (the provider answered HTTP {status}; the agent was told so and the request was not repeated). Add credits or raise the key's limit at the provider, then go on.": {
        'en': "{provider}: the credits are used up (the provider answered HTTP {status}; the agent was told so and the request was not repeated). Add credits or raise the key's limit at the provider, then go on.",
        'de': '{provider}: Das Guthaben ist aufgebraucht (der Anbieter antwortete mit HTTP {status}; dem Agenten wurde das gesagt, die Anfrage wurde nicht wiederholt). Laden Sie Guthaben auf oder erhöhen Sie das Limit des Schlüssels beim Anbieter, dann geht es weiter.'},
    'It says: {text}': {
        'en': 'It says: {text}',
        'de': 'Meldung: {text}'},
    'Last at {time}.': {
        'en': 'Last at {time}.',
        'de': 'Zuletzt um {time}.'},
    "OpenRouter, Mistral or Melious: the kind, URL, Anthropic API and key secret are filled in from sandbox-ai's preset (sandbox-ai llm add --provider)": {
        'en': "OpenRouter, Mistral or Melious: the kind, URL, Anthropic API and key secret are filled in from sandbox-ai's preset (sandbox-ai llm add --provider)",
        'de': 'OpenRouter, Mistral oder Melious: Art, URL, Anthropic-API und Schlüssel-Geheimnis werden aus der Vorgabe von sandbox-ai ausgefüllt (sandbox-ai llm add --provider)'},
    "Where the provider's requests go": {
        'en': "Where the provider's requests go",
        'de': 'Wohin die Anfragen an diesen Anbieter gehen'},
    'Could not read the providers: {error}': {
        'en': 'Could not read the providers: {error}',
        'de': 'Die Anbieter konnten nicht gelesen werden: {error}'},
    'Greyed (they take no chat, no agent can use them): {count}': {
        'en': 'Greyed (they take no chat, no agent can use them): {count}',
        'de': 'Ausgegraut (ohne Chat, kein Agent kann sie nutzen): {count}'},
    'It takes no chat completions: no agent can use it.': {
        'en': 'It takes no chat completions: no agent can use it.',
        'de': 'Es nimmt keine Chat-Completions an: Kein Agent kann es nutzen.'},
    'not a list of providers': {
        'en': 'not a list of providers',
        'de': 'keine Liste von Anbietern'},
    'The cloud providers (OpenRouter, Mistral, Melious) need sandbox-ai 0.2.72 or newer: update it on that host.': {
        'en': 'The cloud providers (OpenRouter, Mistral, Melious) need sandbox-ai 0.2.72 or newer: update it on that host.',
        'de': 'Die Cloud-Anbieter (OpenRouter, Mistral, Melious) brauchen sandbox-ai 0.2.72 oder neuer: Aktualisieren Sie es auf diesem Host.'},
    '{provider} cannot be used with {agent}: {reason}': {
        'en': '{provider} cannot be used with {agent}: {reason}',
        'de': '{provider} lässt sich nicht mit {agent} nutzen: {reason}'},
    'it does not offer the API {agent} speaks': {
        'en': 'it does not offer the API {agent} speaks',
        'de': 'es bietet die API nicht an, die {agent} spricht'},
    'no tool calling': {
        'en': 'no tool calling',
        'de': 'kein Tool-Aufruf'},
    'Not a provider: {name}': {
        'en': 'Not a provider: {name}',
        'de': 'Kein Anbieter: {name}'},
    'credits used up': {
        'en': 'credits used up',
        'de': 'Guthaben aufgebraucht'},
    '{provider}: credits used up': {
        'en': '{provider}: credits used up',
        'de': '{provider}: Guthaben aufgebraucht'},
    'Credits used up': {
        'en': 'Credits used up',
        'de': 'Guthaben aufgebraucht'},
    'Open its console…': {
        'en': 'Open its console…',
        'de': 'Seine Konsole öffnen…'},
    "ARTEX's console": {
        'en': "ARTEX's console",
        'de': 'Konsole von ARTEX'},
    "ARTEX's console: {run}": {
        'en': "ARTEX's console: {run}",
        'de': 'Konsole von ARTEX: {run}'},
    'Address: {url}': {
        'en': 'Address: {url}',
        'de': 'Adresse: {url}'},
    'User: {user}': {
        'en': 'User: {user}',
        'de': 'Benutzer: {user}'},
    'Password: {password}': {
        'en': 'Password: {password}',
        'de': 'Passwort: {password}'},
    "ARTEX's data (its findings) of these sessions is kept unless you delete it too. Kept, sandbox-ai artex data lists it; back it up with: podman volume export VOLUME --output artex-data.tar": {
        'en': "ARTEX's data (its findings) of these sessions is kept unless you delete it too. Kept, sandbox-ai artex data lists it; back it up with: podman volume export VOLUME --output artex-data.tar",
        'de': 'Die Daten von ARTEX (seine Funde) dieser Sitzungen bleiben, wenn Sie sie nicht mitlöschen. Behaltene Daten listet sandbox-ai artex data auf; sichern Sie sie mit: podman volume export VOLUME --output artex-data.tar'},
    "Delete ARTEX's data too": {
        'en': "Delete ARTEX's data too",
        'de': 'Daten von ARTEX mitlöschen'},
    "Keep ARTEX's data": {
        'en': "Keep ARTEX's data",
        'de': 'Daten von ARTEX behalten'},
    'Its data (findings, database, skills) is kept with the session in the Podman volume {volume}. Back it up: {command}': {
        'en': 'Its data (findings, database, skills) is kept with the session in the Podman volume {volume}. Back it up: {command}',
        'de': 'Seine Daten (Funde, Datenbank, Skills) bleiben mit der Sitzung im Podman-Volume {volume}. Sichern: {command}'},
    'Its data is new at every start (gone with the run).': {
        'en': 'Its data is new at every start (gone with the run).',
        'de': 'Seine Daten sind bei jedem Start neu (gehen mit dem Lauf verloren).'},
    'It opens in your browser: log in with this user and password. The password is new at every start of ARTEX.': {
        'en': 'It opens in your browser: log in with this user and password. The password is new at every start of ARTEX.',
        'de': 'Sie öffnet sich in Ihrem Browser: Melden Sie sich mit diesem Benutzer und Passwort an. Das Passwort ist bei jedem Start von ARTEX neu.'},
    'Parsed': {
        'en': 'Parsed',
        'de': 'Geparst'},
    "Show sandbox-ai's own representation of the request and its answer (the record as parsed: headers as a list, the body decoded and indented, sandbox-ai's own fields) instead of the bytes as they went over the wire": {
        'en': "Show sandbox-ai's own representation of the request and its answer (the record as parsed: headers as a list, the body decoded and indented, sandbox-ai's own fields) instead of the bytes as they went over the wire",
        'de': 'sandbox-ais eigene Darstellung von Anfrage und Antwort zeigen (der Eintrag wie geparst: Header als Liste, der Inhalt entpackt und eingerückt, sandbox-ais eigene Felder) statt der Bytes, wie sie über die Leitung gingen'},
    'message|All': {
        'en': 'message|All',
        'de': 'Alles'},
    'Part of the request': {
        'en': 'Part of the request',
        'de': 'Teil der Anfrage'},
    'Whole response': {
        'en': 'Whole response',
        'de': 'Ganze Antwort'},
    'Rebuilt from the parsed record, not byte for byte: header order and spelling as parsed, HTTP/1.1 assumed (a record of a sandbox-ai before 0.2.84).': {
        'en': 'Rebuilt from the parsed record, not byte for byte: header order and spelling as parsed, HTTP/1.1 assumed (a record of a sandbox-ai before 0.2.84).',
        'de': 'Aus dem geparsten Eintrag nachgebaut, nicht Byte für Byte: Reihenfolge und Schreibweise der Header wie geparst, HTTP/1.1 angenommen (ein Eintrag eines sandbox-ai vor 0.2.84).'},
    'Not sent to the target: the proxy refused it. Shown as the agent sent it, rebuilt from the parsed record.': {
        'en': 'Not sent to the target: the proxy refused it. Shown as the agent sent it, rebuilt from the parsed record.',
        'de': 'Nicht an das Ziel gesendet: Der Proxy hat sie abgelehnt. Gezeigt, wie der Agent sie gesendet hat, aus dem geparsten Eintrag nachgebaut.'},
    'The credentials the proxy put in are stars of the same length: {headers}.': {
        'en': 'The credentials the proxy put in are stars of the same length: {headers}.',
        'de': 'Die Zugangsdaten, die der Proxy eingesetzt hat, sind Sterne derselben Länge: {headers}.'},
    "The body is as the proxy passed it on to the agent (the model relay rewrote or replaced the server's).": {
        'en': "The body is as the proxy passed it on to the agent (the model relay rewrote or replaced the server's).",
        'de': 'Der Inhalt ist so, wie der Proxy ihn an den Agenten weitergab (das Modell-Relay hat den des Servers umgeschrieben oder ersetzt).'},
    'The chunk framing is not shown: the body as logged is not the bytes it framed.': {
        'en': 'The chunk framing is not shown: the body as logged is not the bytes it framed.',
        'de': 'Die Chunk-Rahmung wird nicht gezeigt: Der protokollierte Inhalt sind nicht die Bytes, die sie gerahmt hat.'},
    'Binary, {size} bytes: shown as a hex dump.': {
        'en': 'Binary, {size} bytes: shown as a hex dump.',
        'de': 'Binär, {size} Bytes: als Hex-Dump gezeigt.'},
    'host': {
        'en': 'host',
        'de': 'Host'},
    'Only requests to this host; *.example.org: it and every name below it': {
        'en': 'Only requests to this host; *.example.org: it and every name below it',
        'de': 'Nur Anfragen an diesen Host; *.example.org: er und jeder Name darunter'},
    'method': {
        'en': 'method',
        'de': 'Methode'},
    'Only requests of this method': {
        'en': 'Only requests of this method',
        'de': 'Nur Anfragen mit dieser Methode'},
    'status': {
        'en': 'status',
        'de': 'Status'},
    'Only answers of this status: 404, a class like 4xx, none (no answer) or refused; several with commas': {
        'en': 'Only answers of this status: 404, a class like 4xx, none (no answer) or refused; several with commas',
        'de': 'Nur Antworten mit diesem Status: 404, eine Klasse wie 4xx, none (keine Antwort) oder refused; mehrere mit Kommas'},
    'Outcome': {
        'en': 'Outcome',
        'de': 'Ergebnis'},
    'Only requests the proxy let through, refused, asked a human about, let through because of pentest-all, or that ended in an error': {
        'en': 'Only requests the proxy let through, refused, asked a human about, let through because of pentest-all, or that ended in an error',
        'de': 'Nur Anfragen, die der Proxy durchließ, ablehnte, bei denen er einen Menschen fragte, die er wegen pentest-all durchließ oder die mit einem Fehler endeten'},
    'content type': {
        'en': 'content type',
        'de': 'Inhaltstyp'},
    'Only answers whose media type holds this (image, json …)': {
        'en': 'Only answers whose media type holds this (image, json …)',
        'de': 'Nur Antworten, deren Medientyp dies enthält (image, json …)'},
    'min. size': {
        'en': 'min. size',
        'de': 'min. Größe'},
    'Only requests of at least this many bytes in and out (10k, 2M)': {
        'en': 'Only requests of at least this many bytes in and out (10k, 2M)',
        'de': 'Nur Anfragen mit mindestens so vielen Bytes hin und zurück (10k, 2M)'},
    'max. size': {
        'en': 'max. size',
        'de': 'max. Größe'},
    'Only requests of at most this many bytes in and out (10k, 2M)': {
        'en': 'Only requests of at most this many bytes in and out (10k, 2M)',
        'de': 'Nur Anfragen mit höchstens so vielen Bytes hin und zurück (10k, 2M)'},
    'from': {
        'en': 'from',
        'de': 'von'},
    'Only requests from this time on: 10:15, 2026-12-19, 2026-12-19T10:15': {
        'en': 'Only requests from this time on: 10:15, 2026-12-19, 2026-12-19T10:15',
        'de': 'Nur Anfragen ab dieser Zeit: 10:15, 2026-12-19, 2026-12-19T10:15'},
    'to': {
        'en': 'to',
        'de': 'bis'},
    'Only requests up to this time: 10:15, 2026-12-19, 2026-12-19T10:15': {
        'en': 'Only requests up to this time: 10:15, 2026-12-19, 2026-12-19T10:15',
        'de': 'Nur Anfragen bis zu dieser Zeit: 10:15, 2026-12-19, 2026-12-19T10:15'},
    'Clear filters': {
        'en': 'Clear filters',
        'de': 'Filter leeren'},
    'Show every request again: all filters emptied': {
        'en': 'Show every request again: all filters emptied',
        'de': 'Wieder jede Anfrage zeigen: alle Filter geleert'},
    'search in requests and answers': {
        'en': 'search in requests and answers',
        'de': 'in Anfragen und Antworten suchen'},
    'Search in requests and answers': {
        'en': 'Search in requests and answers',
        'de': 'In Anfragen und Antworten suchen'},
    'Search the whole message of each request and its answer as it went over the wire: the request line, the headers, the bodies as logged': {
        'en': 'Search the whole message of each request and its answer as it went over the wire: the request line, the headers, the bodies as logged',
        'de': 'Die ganze Nachricht jeder Anfrage und ihrer Antwort durchsuchen, wie sie über die Leitung ging: die Anfragezeile, die Header, die Inhalte wie protokolliert'},
    'Aa': {
        'en': 'Aa',
        'de': 'Aa'},
    'Upper and lower case differ': {
        'en': 'Upper and lower case differ',
        'de': 'Groß- und Kleinschreibung unterscheiden'},
    'The search is a regular expression': {
        'en': 'The search is a regular expression',
        'de': 'Die Suche ist ein regulärer Ausdruck'},
    'Regular expression': {
        'en': 'Regular expression',
        'de': 'Regulärer Ausdruck'},
    'only matching': {
        'en': 'only matching',
        'de': 'nur Treffer'},
    'Show only the requests whose request or answer holds the search': {
        'en': 'Show only the requests whose request or answer holds the search',
        'de': 'Nur die Anfragen zeigen, deren Anfrage oder Antwort die Suche enthält'},
    'not a regular expression': {
        'en': 'not a regular expression',
        'de': 'kein regulärer Ausdruck'},
    '{at} of {count}': {
        'en': '{at} of {count}',
        'de': '{at} von {count}'},
    'any outcome': {
        'en': 'any outcome',
        'de': 'jedes Ergebnis'},
    'asked': {
        'en': 'asked',
        'de': 'gefragt'},
    'passed by pentest-all': {
        'en': 'passed by pentest-all',
        'de': 'durch pentest-all durchgelassen'},
    '.*': {
        'en': '.*',
        'de': '.*'},
    'Copy as…': {
        'en': 'Copy as…',
        'de': 'Kopieren als…'},
    'Copy as curl command': {
        'en': 'Copy as curl command',
        'de': 'Als curl-Befehl kopieren'},
    'Copy as Python script': {
        'en': 'Copy as Python script',
        'de': 'Als Python-Skript kopieren'},
    'Copy as Ruby script': {
        'en': 'Copy as Ruby script',
        'de': 'Als Ruby-Skript kopieren'},
    'Choose one request.': {
        'en': 'Choose one request.',
        'de': 'Eine Anfrage auswählen.'},
    'This record holds no HTTP request.': {
        'en': 'This record holds no HTTP request.',
        'de': 'Dieser Eintrag enthält keine HTTP-Anfrage.'},
    'This sandbox-ai cannot do it yet: update it.': {
        'en': 'This sandbox-ai cannot do it yet: update it.',
        'de': 'Dieses sandbox-ai kann das noch nicht: bitte aktualisieren.'},
    'What a choice brings is pairs of --pentest-scope, --pentest-rate or --pentest-window and a value.': {
        'en': 'What a choice brings is pairs of --pentest-scope, --pentest-rate or --pentest-window and a value.',
        'de': 'Eine Auswahl bringt Paare aus --pentest-scope, --pentest-rate oder --pentest-window und einem Wert mit.'},
}
