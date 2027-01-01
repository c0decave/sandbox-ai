"""English and German texts of the app, part 1 of 13 (i18n.TEXTS: every entry has both). The window of a run's network allowances (user 2026-12-10)...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == The window of a run's network allowances (user 2026-12-10) ==
    'Network allowances of {run}': {
        'en': 'Network allowances of {run}',
        'de': 'Netzwerk-Freigaben von {run}'},
    'Network allowances…': {
        'en': 'Network allowances…',
        'de': 'Netzwerk-Freigaben…'},
    'Network allowances': {
        'en': 'Network allowances',
        'de': 'Netzwerk-Freigaben'},
    'A window with everything the selected sandbox may reach now - names, addresses, ports, networks, DNS - each with its source and how long it holds: revoke the selection or all of it, keep it for later starts, untaint, copy (sandbox-ai net show, net revoke)': {
        'en': 'A window with everything the selected sandbox may reach now - names, addresses, ports, networks, DNS - each with its source and how long it holds: revoke the selection or all of it, keep it for later starts, untaint, copy (sandbox-ai net show, net revoke)',
        'de': 'Ein Fenster mit allem, was die gewählte Sandbox jetzt erreichen darf - Namen, Adressen, Ports, Netze, DNS - jeweils mit Quelle und Dauer: die Auswahl oder alles zurücknehmen, für spätere Starts behalten, Taint aufheben, kopieren (sandbox-ai net show, net revoke)'},
    'Take back what was allowed during the run (sandbox-ai net revoke): a window with everything the selected sandbox may reach now, to revoke the selection or all of it, keep it for later starts and more': {
        'en': 'Take back what was allowed during the run (sandbox-ai net revoke): a window with everything the selected sandbox may reach now, to revoke the selection or all of it, keep it for later starts and more',
        'de': 'Zurücknehmen, was während des Laufs erlaubt wurde (sandbox-ai net revoke): ein Fenster mit allem, was die gewählte Sandbox jetzt erreichen darf - die Auswahl oder alles zurücknehmen, für spätere Starts behalten und mehr'},
    'Kept in {project}: {what}': {
        'en': 'Kept in {project}: {what}',
        'de': 'Behalten in {project}: {what}'},
    'What its start opened cannot be taken back while it runs. This takes it out of where it comes from, so that it is not open from the next start: the project file or the saved options of a kept session (shown first, asked first); for the rest it says where it comes from and what to do': {
        'en': 'What its start opened cannot be taken back while it runs. This takes it out of where it comes from, so that it is not open from the next start: the project file or the saved options of a kept session (shown first, asked first); for the rest it says where it comes from and what to do',
        'de': 'Was sein Start geöffnet hat, lässt sich im Lauf nicht zurücknehmen. Das nimmt es dort heraus, woher es kommt, damit es ab dem nächsten Start nicht mehr offen ist: aus der Projektdatei oder den gespeicherten Optionen einer behaltenen Sitzung (erst gezeigt, erst gefragt); für alles andere steht da, woher es kommt und was zu tun ist'},
    'Keep selection for later starts…': {
        'en': 'Keep selection for later starts…',
        'de': 'Auswahl für spätere Starts behalten…'},
    "Keep what you selected for later starts: its names, addresses, networks, DNS servers and ports go into the project's trusted .sandbox-ai.json (sandbox-ai keep NAME --only ID); no Git logins, keys or variables. A row that cannot be kept says why.": {
        'en': "Keep what you selected for later starts: its names, addresses, networks, DNS servers and ports go into the project's trusted .sandbox-ai.json (sandbox-ai keep NAME --only ID); no Git logins, keys or variables. A row that cannot be kept says why.",
        'de': 'Das Gewählte für spätere Starts behalten: seine Namen, Adressen, Netze, DNS-Server und Ports kommen in die vertraute .sandbox-ai.json des Projekts (sandbox-ai keep NAME --only ID); keine Git-Logins, Schlüssel oder Variablen. Eine Zeile, die sich nicht behalten lässt, sagt warum.'},
    'Reading what the project file lacks…': {
        'en': 'Reading what the project file lacks…',
        'de': 'Lese, was der Projektdatei fehlt…'},
    'Reading where it comes from…': {
        'en': 'Reading where it comes from…',
        'de': 'Lese, woher es kommt…'},
    '{run} keeps what its start opened until it ends: a running sandbox cannot take it back. A start after it goes without.': {
        'en': '{run} keeps what its start opened until it ends: a running sandbox cannot take it back. A start after it goes without.',
        'de': '{run} behält, was sein Start geöffnet hat, bis er endet: eine laufende Sandbox kann es nicht zurücknehmen. Ein Start danach kommt ohne aus.'},
    '{run} does not run any more: there is nothing to keep.': {
        'en': '{run} does not run any more: there is nothing to keep.',
        'de': '{run} läuft nicht mehr: es gibt nichts zu behalten.'},
    'Nothing can be kept: {why}': {
        'en': 'Nothing can be kept: {why}',
        'de': 'Nichts lässt sich behalten: {why}'},
    'Keep what you chose for later starts in {project}? Every later start of that project gets it:': {
        'en': 'Keep what you chose for later starts in {project}? Every later start of that project gets it:',
        'de': 'Das Gewählte für spätere Starts in {project} behalten? Jeder spätere Start dieses Projekts bekommt es:'},
    'Some of it was allowed once or by --ask allow: sandbox-ai keep does not tick it, and keeps it because you chose it.': {
        'en': 'Some of it was allowed once or by --ask allow: sandbox-ai keep does not tick it, and keeps it because you chose it.',
        'de': 'Einiges wurde nur einmal oder durch --ask allow erlaubt: sandbox-ai keep hakt es nicht an und behält es, weil Sie es gewählt haben.'},
    'The saved options of the session {name} cannot be read: {error}': {
        'en': 'The saved options of the session {name} cannot be read: {error}',
        'de': 'Die gespeicherten Optionen der Sitzung {name} lassen sich nicht lesen: {error}'},
    'Take this out for the next start?': {
        'en': 'Take this out for the next start?',
        'de': 'Das für den nächsten Start herausnehmen?'},
    '(--allow-domain also opens every name below the domain: they go with it.)': {
        'en': '(--allow-domain also opens every name below the domain: they go with it.)',
        'de': '(--allow-domain öffnet auch jeden Namen unterhalb der Domain: sie gehen mit.)'},
    'The session is not started: its saved options are changed, and its later starts (resume) go without it.': {
        'en': 'The session is not started: its saved options are changed, and its later starts (resume) go without it.',
        'de': 'Die Sitzung wird nicht gestartet: ihre gespeicherten Optionen werden geändert, und ihre späteren Starts (resume) bekommen es dann nicht mehr.'},
    'Choose what to keep first.': {
        'en': 'Choose what to keep first.',
        'de': 'Wählen Sie zuerst, was behalten werden soll.'},
    'nothing new': {
        'en': 'nothing new',
        'de': 'nichts Neues'},
    '{what}: not saved (it is not listed any more, or sandbox-ai keep never saves it).': {
        'en': '{what}: not saved (it is not listed any more, or sandbox-ai keep never saves it).',
        'de': '{what}: nicht gespeichert (es steht nicht mehr in der Liste, oder sandbox-ai keep speichert es nie).'},
    'the project file {path}: {what}': {
        'en': 'the project file {path}: {what}',
        'de': 'die Projektdatei {path}: {what}'},
    'the saved options of the session {name}: {what}': {
        'en': 'the saved options of the session {name}: {what}',
        'de': 'die gespeicherten Optionen der Sitzung {name}: {what}'},
    'Removed from {path}: {what}': {
        'en': 'Removed from {path}: {what}',
        'de': 'Entfernt aus {path}: {what}'},
    'Removed from the saved options of the session {name}: {what}': {
        'en': 'Removed from the saved options of the session {name}: {what}',
        'de': 'Entfernt aus den gespeicherten Optionen der Sitzung {name}: {what}'},
    'The running sandbox keeps it until it ends: a running sandbox cannot take back what its start opened. A start after it goes without.': {
        'en': 'The running sandbox keeps it until it ends: a running sandbox cannot take back what its start opened. A start after it goes without.',
        'de': 'Die laufende Sandbox behält es, bis sie endet: eine laufende Sandbox kann nicht zurücknehmen, was ihr Start geöffnet hat. Ein Start danach kommt ohne aus.'},
    'Nothing of what you chose can be kept:': {
        'en': 'Nothing of what you chose can be kept:',
        'de': 'Nichts von dem, was Sie gewählt haben, lässt sich behalten:'},
    'not read': {
        'en': 'not read',
        'de': 'nicht gelesen'},
    'The project file is written again without it and trusted as it is then, as Apply on the Board does (what it holds now is kept as a copy). The changes:': {
        'en': 'The project file is written again without it and trusted as it is then, as Apply on the Board does (what it holds now is kept as a copy). The changes:',
        'de': 'Die Projektdatei wird ohne es neu geschrieben und so, wie sie dann ist, vertraut, wie Anwenden auf dem Board es tut (was sie jetzt enthält, bleibt als Kopie erhalten). Die Änderungen:'},
    'Not removable here:': {
        'en': 'Not removable here:',
        'de': 'Hier nicht entfernbar:'},
    '{path} changed meanwhile: look at it again.': {
        'en': '{path} changed meanwhile: look at it again.',
        'de': '{path} hat sich inzwischen geändert: sehen Sie es sich noch einmal an.'},
    'Not removed from {path}: {error}': {
        'en': 'Not removed from {path}: {error}',
        'de': 'Nicht entfernt aus {path}: {error}'},
    'Not removed from the saved options of the session {name}: {error}': {
        'en': 'Not removed from the saved options of the session {name}: {error}',
        'de': 'Nicht entfernt aus den gespeicherten Optionen der Sitzung {name}: {error}'},
    '{what}: the project file {path} cannot be read: {error}': {
        'en': '{what}: the project file {path} cannot be read: {error}',
        'de': '{what}: die Projektdatei {path} lässt sich nicht lesen: {error}'},
    'the project file now': {
        'en': 'the project file now',
        'de': 'die Projektdatei jetzt'},
    'without it': {
        'en': 'without it',
        'de': 'ohne es'},
    '{what}: {path} cannot be used as it is ({problems}): look at it on the Board.': {
        'en': '{what}: {path} cannot be used as it is ({problems}): look at it on the Board.',
        'de': '{what}: {path} lässt sich so nicht verwenden ({problems}): sehen Sie es sich auf dem Board an.'},
    '{what}: {path} is not the version you trusted last (it was changed since - by the agent or another window): look at it on the Board first; Apply there writes and trusts what you see.': {
        'en': '{what}: {path} is not the version you trusted last (it was changed since - by the agent or another window): look at it on the Board first; Apply there writes and trusts what you see.',
        'de': '{what}: {path} ist nicht die Version, der Sie zuletzt vertraut haben (sie wurde seither geändert - vom Agenten oder einem anderen Fenster): sehen Sie sie sich zuerst auf dem Board an; Anwenden dort schreibt und vertraut, was Sie sehen.'},
    '{what}: the project file {path} has not got it any more (the start read an older version): there is nothing to remove there.': {
        'en': '{what}: the project file {path} has not got it any more (the start read an older version): there is nothing to remove there.',
        'de': '{what}: die Projektdatei {path} enthält es nicht mehr (der Start hat eine ältere Version gelesen): dort ist nichts zu entfernen.'},
    'Passed by name, not released by you: there is nothing of yours to keep (keep its name instead).': {
        'en': 'Passed by name, not released by you: there is nothing of yours to keep (keep its name instead).',
        'de': 'Namentlich durchgelassen, nicht von Ihnen freigegeben: es gibt nichts von Ihnen zu behalten (behalten Sie stattdessen seinen Namen).'},
    "Its start opened it: this run was not given it, so there is nothing to keep (the project file, the saved options or the start's own options have it already).": {
        'en': "Its start opened it: this run was not given it, so there is nothing to keep (the project file, the saved options or the start's own options have it already).",
        'de': 'Sein Start hat es geöffnet: dieser Lauf hat es nicht bekommen, also gibt es nichts zu behalten (die Projektdatei, die gespeicherten Optionen oder die eigenen Optionen des Starts haben es schon).'},
    'A key or a variable is never kept for later starts: secrets never go into a project file.': {
        'en': 'A key or a variable is never kept for later starts: secrets never go into a project file.',
        'de': 'Ein Schlüssel oder eine Variable wird nie für spätere Starts behalten: Geheimnisse kommen nie in eine Projektdatei.'},
    'A Git login is never kept for later starts: its token never goes into a project file (sandbox-ai git-logins, or --git-token-env at the start).': {
        'en': 'A Git login is never kept for later starts: its token never goes into a project file (sandbox-ai git-logins, or --git-token-env at the start).',
        'de': 'Ein Git-Login wird nie für spätere Starts behalten: sein Token kommt nie in eine Projektdatei (sandbox-ai git-logins oder --git-token-env beim Start).'},
    'This kind of allowance is not kept for later starts.': {
        'en': 'This kind of allowance is not kept for later starts.',
        'de': 'Diese Art von Freigabe wird nicht für spätere Starts behalten.'},
    'Its project file has it already, or it lies below a wildcard that is kept instead: there is nothing to add.': {
        'en': 'Its project file has it already, or it lies below a wildcard that is kept instead: there is nothing to add.',
        'de': 'Seine Projektdatei hat es schon, oder es liegt unter einem Platzhalter, der stattdessen behalten wird: es gibt nichts hinzuzufügen.'},
    'sandbox-ai keep never saves it.': {
        'en': 'sandbox-ai keep never saves it.',
        'de': 'sandbox-ai keep speichert es nie.'},
    'Revoke everything allowed during this run…': {
        'en': 'Revoke everything allowed during this run…',
        'de': 'Alles zurücknehmen, was in diesem Lauf erlaubt wurde…'},
    'Revoke everything allowed during this run': {
        'en': 'Revoke everything allowed during this run',
        'de': 'Alles zurücknehmen, was in diesem Lauf erlaubt wurde'},
    'Revoke everything allowed during this run?': {
        'en': 'Revoke everything allowed during this run?',
        'de': 'Alles zurücknehmen, was in diesem Lauf erlaubt wurde?'},
    'This takes back everything the run was given since its start (a connection open to it now ends too). What its start opened stays.': {
        'en': 'This takes back everything the run was given since its start (a connection open to it now ends too). What its start opened stays.',
        'de': 'Das nimmt alles zurück, was der Lauf seit seinem Start bekommen hat (eine jetzt dorthin offene Verbindung endet ebenfalls). Was sein Start geöffnet hat, bleibt.'},
    'Take back everything this run was given since its start (all of it, whatever the filter shows): names, addresses, ports, networks, DNS, Git logins, API keys, variables. What its start opened stays.': {
        'en': 'Take back everything this run was given since its start (all of it, whatever the filter shows): names, addresses, ports, networks, DNS, Git logins, API keys, variables. What its start opened stays.',
        'de': 'Alles zurücknehmen, was dieser Lauf seit seinem Start bekommen hat (alles, was der Filter auch zeigt): Namen, Adressen, Ports, Netze, DNS, Git-Logins, API-Schlüssel, Variablen. Was sein Start geöffnet hat, bleibt.'},
    'Nothing was allowed during this run (what its start opened stays).': {
        'en': 'Nothing was allowed during this run (what its start opened stays).',
        'de': 'In diesem Lauf wurde nichts erlaubt (was sein Start geöffnet hat, bleibt).'},
    'Nothing is read yet.': {
        'en': 'Nothing is read yet.',
        'de': 'Es ist noch nichts gelesen.'},
    'Remove at the next start…': {
        'en': 'Remove at the next start…',
        'de': 'Beim nächsten Start entfernen…'},
    'Remove at the next start': {
        'en': 'Remove at the next start',
        'de': 'Beim nächsten Start entfernen'},
    'Choose a row that comes from its start first.': {
        'en': 'Choose a row that comes from its start first.',
        'de': 'Wählen Sie zuerst eine Zeile, die von seinem Start kommt.'},
    'Everything chosen can be revoked now.': {
        'en': 'Everything chosen can be revoked now.',
        'de': 'Alles Gewählte lässt sich jetzt zurücknehmen.'},
    'Revoke by typing…': {
        'en': 'Revoke by typing…',
        'de': 'Per Eingabe zurücknehmen…'},
    'Revoke by typing': {
        'en': 'Revoke by typing',
        'de': 'Per Eingabe zurücknehmen'},
    'The older form: type the names, ports or networks to revoke (sandbox-ai net revoke), also what this list does not show': {
        'en': 'The older form: type the names, ports or networks to revoke (sandbox-ai net revoke), also what this list does not show',
        'de': 'Die ältere Form: Namen, Ports oder Netze zum Zurücknehmen eintippen (sandbox-ai net revoke), auch was diese Liste nicht zeigt'},
    'Not available here.': {
        'en': 'Not available here.',
        'de': 'Hier nicht verfügbar.'},
    'It ended: nothing can be changed any more.': {
        'en': 'It ended: nothing can be changed any more.',
        'de': 'Sie ist beendet: Es lässt sich nichts mehr ändern.'},
    '{run} has ended: nothing can be changed any more. The list is what it had last.': {
        'en': '{run} has ended: nothing can be changed any more. The list is what it had last.',
        'de': '{run} ist beendet: Es lässt sich nichts mehr ändern. Die Liste zeigt, was zuletzt galt.'},
    'State of the run': {
        'en': 'State of the run',
        'de': 'Zustand des Laufs'},
    'What went wrong': {
        'en': 'What went wrong',
        'de': 'Was schiefging'},
    '{count} of {total} selected can be revoked; the rest stays (it was opened by its start): Remove at the next start… says what to do.': {
        'en': '{count} of {total} selected can be revoked; the rest stays (it was opened by its start): Remove at the next start… says what to do.',
        'de': '{count} von {total} Gewählten lassen sich zurücknehmen; der Rest bleibt (sein Start hat es geöffnet): Beim nächsten Start entfernen… sagt, was zu tun ist.'},
    'Revoked; reading what it may reach now…': {
        'en': 'Revoked; reading what it may reach now…',
        'de': 'Zurückgenommen; liest, was sie jetzt erreichen darf…'},
    'Revoked; the list cannot be read again to check it: {error}': {
        'en': 'Revoked; the list cannot be read again to check it: {error}',
        'de': 'Zurückgenommen; die Liste lässt sich zur Prüfung nicht erneut lesen: {error}'},
    'Not applied: still allowed: {what}': {
        'en': 'Not applied: still allowed: {what}',
        'de': 'Nicht wirksam: noch erlaubt: {what}'},
    'this run and every start of the project': {
        'en': 'this run and every start of the project',
        'de': 'dieser Lauf und jeder Start des Projekts'},
    'Passed by name, not released by you: revoke its name instead (every connection there proves it again).': {
        'en': 'Passed by name, not released by you: revoke its name instead (every connection there proves it again).',
        'de': 'Über den Namen durchgelassen, nicht von Ihnen freigegeben: Nehmen Sie stattdessen seinen Namen zurück (jede Verbindung dorthin beweist ihn erneut).'},
    'It was opened by its start ({source}): a running sandbox cannot take it back. Remove at the next start… says what to do.': {
        'en': 'It was opened by its start ({source}): a running sandbox cannot take it back. Remove at the next start… says what to do.',
        'de': 'Sein Start hat es geöffnet ({source}): Eine laufende Sandbox kann es nicht zurücknehmen. Beim nächsten Start entfernen… sagt, was zu tun ist.'},
    'It was opened at its start (a wildcard of its options): a running sandbox cannot take it back. Remove at the next start… says what to do.': {
        'en': 'It was opened at its start (a wildcard of its options): a running sandbox cannot take it back. Remove at the next start… says what to do.',
        'de': 'Es wurde bei seinem Start geöffnet (ein Platzhalter seiner Optionen): Eine laufende Sandbox kann es nicht zurücknehmen. Beim nächsten Start entfernen… sagt, was zu tun ist.'},
    '{what}: not released by you - its released name proved itself there. Revoke the name instead: every connection there proves it again.': {
        'en': '{what}: not released by you - its released name proved itself there. Revoke the name instead: every connection there proves it again.',
        'de': '{what}: nicht von Ihnen freigegeben - der freigegebene Name hat sich dort bewiesen. Nehmen Sie stattdessen den Namen zurück: Jede Verbindung dorthin beweist ihn erneut.'},
    '{what}: it comes from the project file (.sandbox-ai.json). Take it out of it - Show on the Board, remove the part, Apply - and it is closed from the next start.': {
        'en': '{what}: it comes from the project file (.sandbox-ai.json). Take it out of it - Show on the Board, remove the part, Apply - and it is closed from the next start.',
        'de': '{what}: es kommt aus der Projektdatei (.sandbox-ai.json). Nehmen Sie es dort heraus - Auf dem Board zeigen, den Teil entfernen, Übernehmen - und es ist ab dem nächsten Start zu.'},
    '{what}: it is approved always for the project. Approvals › Inspection › Remembered › Forget… takes it back for the next start.': {
        'en': '{what}: it is approved always for the project. Approvals › Inspection › Remembered › Forget… takes it back for the next start.',
        'de': '{what}: es ist für das Projekt immer freigegeben. Freigaben › Inspektion › Gemerkt › Vergessen… nimmt es für den nächsten Start zurück.'},
    "{what}: the administrator's policy opens it. Only your administrator changes that.": {
        'en': "{what}: the administrator's policy opens it. Only your administrator changes that.",
        'de': '{what}: Die Richtlinie des Administrators öffnet es. Nur Ihr Administrator ändert das.'},
    "{what}: it was opened by {source}; a running sandbox cannot take it back. Start it again without it (Show on the Board, or the start's options) and it is closed from the next start.": {
        'en': "{what}: it was opened by {source}; a running sandbox cannot take it back. Start it again without it (Show on the Board, or the start's options) and it is closed from the next start.",
        'de': '{what}: es wurde geöffnet von {source}; eine laufende Sandbox kann es nicht zurücknehmen. Starten Sie sie ohne es neu (Auf dem Board zeigen, oder die Optionen des Starts), dann ist es ab dem nächsten Start zu.'},
    '{what}: it was opened at its start (a wildcard of its options); a running sandbox cannot take it back. Start it again without it and it is closed from the next start.': {
        'en': '{what}: it was opened at its start (a wildcard of its options); a running sandbox cannot take it back. Start it again without it and it is closed from the next start.',
        'de': '{what}: es wurde bei seinem Start geöffnet (ein Platzhalter seiner Optionen); eine laufende Sandbox kann es nicht zurücknehmen. Starten Sie sie ohne es neu, dann ist es ab dem nächsten Start zu.'},
    # == Apply over a project file the board was not read from (Board review 2026-12-10) ==
    'The file in the folder is not the version this board was read from (it was changed since - by the agent or another window -, or it could not be used then): writing replaces what it holds now, which the board does not show.': {
        'en': 'The file in the folder is not the version this board was read from (it was changed since - by the agent or another window -, or it could not be used then): writing replaces what it holds now, which the board does not show.',
        'de': 'Die Datei im Ordner ist nicht die Fassung, aus der dieses Board gelesen wurde (sie wurde seitdem geändert - vom Agenten oder einem anderen Fenster - oder sie war damals nicht benutzbar): Schreiben ersetzt, was sie jetzt enthält und das Board nicht zeigt.'},
    'Keys it holds that this sandbox-ai does not know are not written (the launcher would refuse the file): {keys}.': {
        'en': 'Keys it holds that this sandbox-ai does not know are not written (the launcher would refuse the file): {keys}.',
        'de': 'Schlüssel in ihr, die dieses sandbox-ai nicht kennt, werden nicht geschrieben (der Launcher würde die Datei ablehnen): {keys}.'},
    'The file as it is now is kept in {folder}.': {
        'en': 'The file as it is now is kept in {folder}.',
        'de': 'Die Datei, wie sie jetzt ist, wird in {folder} aufbewahrt.'},
    # == New from this sandbox (a session's settings as a new sandbox, a Board project, a preset; 2026-12-09) ==
    'The settings of {name}, as a new board: Apply writes them into a project file, Start starts them.': {
        'en': 'The settings of {name}, as a new board: Apply writes them into a project file, Start starts them.',
        'de': 'Die Einstellungen von {name} als neues Board: Anwenden schreibt sie in eine Projektdatei, Start startet sie.'},
    'New project on the Board': {
        'en': 'New project on the Board',
        'de': 'Neues Projekt auf dem Board'},
    'With its workspaces': {
        'en': 'With its workspaces',
        'de': 'Mit ihren Arbeitsordnern'},
    "Kept: the session's workspaces are part of the preset (each as a folder to fill in, offered with its path of now when the folders are kept). Not kept: a preset for any project.": {
        'en': "Kept: the session's workspaces are part of the preset (each as a folder to fill in, offered with its path of now when the folders are kept). Not kept: a preset for any project.",
        'de': 'Behalten: die Arbeitsordner der Sitzung gehören zur Vorlage (jeder als Ordner zum Ausfüllen, mit seinem jetzigen Pfad angeboten, wenn die Ordner behalten werden). Nicht behalten: eine Vorlage für jedes Projekt.'},
    'The settings of the session {name} ({agent}).': {
        'en': 'The settings of the session {name} ({agent}).',
        'de': 'Die Einstellungen der Sitzung {name} ({agent}).'},
    'Save a preset from the session {name}': {
        'en': 'Save a preset from the session {name}',
        'de': 'Vorlage aus der Sitzung {name} speichern'},
    'Save as preset': {
        'en': 'Save as preset',
        'de': 'Als Vorlage speichern'},
    'Select one session first.': {
        'en': 'Select one session first.',
        'de': 'Wählen Sie zuerst eine Sitzung.'},
    'Only a session keeps the settings it started with.': {
        'en': 'Only a session keeps the settings it started with.',
        'de': 'Nur eine Sitzung behält die Einstellungen, mit denen sie gestartet wurde.'},
    'New from this sandbox': {
        'en': 'New from this sandbox',
        'de': 'Neu aus dieser Sandbox'},
    'A new board with the settings of {name}: its agent, options, MCP servers, toolchains and limits. Nothing is applied or started until you do it on the Board.': {
        'en': 'A new board with the settings of {name}: its agent, options, MCP servers, toolchains and limits. Nothing is applied or started until you do it on the Board.',
        'de': 'Ein neues Board mit den Einstellungen von {name}: Agent, Optionen, MCP-Server, Toolchains und Limits. Nichts wird angewendet oder gestartet, bis Sie es auf dem Board tun.'},
    'The sandbox-ai on {host} is older and cannot do this: update it (sandbox-ai hosts update).': {
        'en': 'The sandbox-ai on {host} is older and cannot do this: update it (sandbox-ai hosts update).',
        'de': 'Das sandbox-ai auf {host} ist älter und kann das nicht: aktualisieren Sie es (sandbox-ai hosts update).'},
    'This sandbox-ai cannot do this: update it.': {
        'en': 'This sandbox-ai cannot do this: update it.',
        'de': 'Dieses sandbox-ai kann das nicht: aktualisieren Sie es.'},
    'Name of the new session': {
        'en': 'Name of the new session',
        'de': 'Name der neuen Sitzung'},
    'The command line it starts with': {
        'en': 'The command line it starts with',
        'de': 'Die Kommandozeile, mit der sie startet'},
    'Start the new sandbox': {
        'en': 'Start the new sandbox',
        'de': 'Die neue Sandbox starten'},
    'Its settings are being read.': {
        'en': 'Its settings are being read.',
        'de': 'Ihre Einstellungen werden gelesen.'},
    'Reading the settings of {name}…': {
        'en': 'Reading the settings of {name}…',
        'de': 'Die Einstellungen von {name} werden gelesen…'},
    'The new sandbox starts with this command line. Change the name if you like, then Start.': {
        'en': 'The new sandbox starts with this command line. Change the name if you like, then Start.',
        'de': 'Die neue Sandbox startet mit dieser Kommandozeile. Ändern Sie den Namen, wenn Sie möchten, dann Start.'},
    'Choose the folder the new sandbox works in.': {
        'en': 'Choose the folder the new sandbox works in.',
        'de': 'Wählen Sie den Ordner, in dem die neue Sandbox arbeitet.'},
    'Starting {name}… (the first start of an image may take a while)': {
        'en': 'Starting {name}… (the first start of an image may take a while)',
        'de': '{name} wird gestartet… (der erste Start eines Images kann dauern)'},
    'Started: {name}. It is in the list of sessions.': {
        'en': 'Started: {name}. It is in the list of sessions.',
        'de': 'Gestartet: {name}. Sie steht in der Liste der Sitzungen.'},
    'New sandbox from {name}': {
        'en': 'New sandbox from {name}',
        'de': 'Neue Sandbox aus {name}'},
    'New sandbox from {name}, without its workspaces': {
        'en': 'New sandbox from {name}, without its workspaces',
        'de': 'Neue Sandbox aus {name}, ohne ihre Arbeitsordner'},
    'Workspace folder of the new sandbox': {
        'en': 'Workspace folder of the new sandbox',
        'de': 'Arbeitsordner der neuen Sandbox'},
    'The folder it works in (/work)': {
        'en': 'The folder it works in (/work)',
        'de': 'Der Ordner, in dem sie arbeitet (/work)'},
    'Workspace folder': {
        'en': 'Workspace folder',
        'de': 'Arbeitsordner'},
    'Start the new session with this command line ({command})': {
        'en': 'Start the new session with this command line ({command})',
        'de': 'Die neue Sitzung mit dieser Kommandozeile starten ({command})'},
    'Its settings could not be read: see what sandbox-ai said below.': {
        'en': 'Its settings could not be read: see what sandbox-ai said below.',
        'de': 'Ihre Einstellungen konnten nicht gelesen werden: Sehen Sie unten, was sandbox-ai sagte.'},
    'A new sandbox cannot be made from it as it is:': {
        'en': 'A new sandbox cannot be made from it as it is:',
        'de': 'Aus ihr kann so keine neue Sandbox gemacht werden:'},
    'Left out, as they belong to the run of {name}: {list}': {
        'en': 'Left out, as they belong to the run of {name}: {list}',
        'de': 'Weggelassen, weil sie zum Lauf von {name} gehören: {list}'},
    'Not started: see what sandbox-ai said below.': {
        'en': 'Not started: see what sandbox-ai said below.',
        'de': 'Nicht gestartet: Sehen Sie unten, was sandbox-ai sagte.'},
    'New sandbox with these settings (with its workspaces)…': {
        'en': 'New sandbox with these settings (with its workspaces)…',
        'de': 'Neue Sandbox mit diesen Einstellungen (mit ihren Arbeitsordnern)…'},
    'New sandbox with these settings (without workspaces)…': {
        'en': 'New sandbox with these settings (without workspaces)…',
        'de': 'Neue Sandbox mit diesen Einstellungen (ohne Arbeitsordner)…'},
    'New project on the Board from this sandbox…': {
        'en': 'New project on the Board from this sandbox…',
        'de': 'Neues Projekt auf dem Board aus dieser Sandbox…'},
    'Without workspaces': {
        'en': 'Without workspaces',
        'de': 'Ohne Arbeitsordner'},
    'Saved as your preset {name}: New from preset… on the Board lists it under My presets.': {
        'en': 'Saved as your preset {name}: New from preset… on the Board lists it under My presets.',
        'de': 'Als Ihre Vorlage {name} gespeichert: Neu aus Vorlage… auf dem Board führt sie unter Meine Vorlagen auf.'},
    'A new session with the same settings - agent, options, MCP servers, toolchains, kits, limits and what its project file adds - and a HOME and conversation of its own (Duplicate… takes those along). Nothing is made until Start.': {
        'en': 'A new session with the same settings - agent, options, MCP servers, toolchains, kits, limits and what its project file adds - and a HOME and conversation of its own (Duplicate… takes those along). Nothing is made until Start.',
        'de': 'Eine neue Sitzung mit denselben Einstellungen - Agent, Optionen, MCP-Server, Toolchains, Kits, Limits und was ihre Projektdatei hinzufügt - und mit eigenem HOME und eigener Unterhaltung (Duplizieren… nimmt beides mit). Nichts wird gemacht, bis Sie auf Start klicken.'},
    'It works on the same workspaces.': {
        'en': 'It works on the same workspaces.',
        'de': 'Sie arbeitet auf denselben Arbeitsordnern.'},
    'Without its workspaces: choose the folder it works in.': {
        'en': 'Without its workspaces: choose the folder it works in.',
        'de': 'Ohne ihre Arbeitsordner: Wählen Sie den Ordner, in dem sie arbeitet.'},
    'A new project cannot be made from it as it is:': {
        'en': 'A new project cannot be made from it as it is:',
        'de': 'Aus ihr kann so kein neues Projekt gemacht werden:'},
    # == license terms of an MCP server (CodeQL: build it on this machine after you accept them; 2026-11-30) ==
    'No image of {name} is published (its license forbids it): Add builds it on this computer from its source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its output is in a terminal tab.': {
        'en': 'No image of {name} is published (its license forbids it): Add builds it on this computer from its source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its output is in a terminal tab.',
        'de': 'Von {name} ist kein Image veröffentlicht (seine Lizenz verbietet es): Hinzufügen baut es auf diesem Computer aus seinem Quelltext, nachdem Sie die {terms} ({url}) akzeptiert haben. Das dauert Minuten und braucht mehrere GB Platz; die Ausgabe steht in einem Terminal-Tab.'},
    'Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the software from its publisher.': {
        'en': 'Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the software from its publisher.',
        'de': 'Gebaut auf diesem Computer aus {repository}, Commit {commit}, {path} (SHA-256 des Quellarchivs {sha256}); UNSIGNIERT: niemand hat das hier gebaute Image signiert. Der Bau dauert Minuten und lädt die Software von ihrem Herausgeber herunter.'},
    'Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes (the software is downloaded from its publisher); its output is in a terminal tab.': {
        'en': 'Built on this computer from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes (the software is downloaded from its publisher); its output is in a terminal tab.',
        'de': 'Gebaut auf diesem Computer aus {repository}, Commit {commit}, {path} (SHA-256 des Quellarchivs {sha256}); UNSIGNIERT: niemand hat das hier gebaute Image signiert. Der Bau dauert Minuten (die Software wird von ihrem Herausgeber heruntergeladen); seine Ausgabe steht in einem Terminal-Tab.'},
    '{entry} has no signed image in its catalog yet. Build it on this computer from its reviewed source and add it UNSIGNED?': {
        'en': '{entry} has no signed image in its catalog yet. Build it on this computer from its reviewed source and add it UNSIGNED?',
        'de': '{entry} hat in seinem Katalog noch kein signiertes Image. Auf diesem Computer aus seinem geprüften Quelltext bauen und UNSIGNIERT hinzufügen?'},
    'No image of {name} is published (its license forbids it): Add builds it on {host} from its source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its output is in a terminal tab.': {
        'en': 'No image of {name} is published (its license forbids it): Add builds it on {host} from its source after you accept the {terms} ({url}). That takes minutes and several GB of disk; its output is in a terminal tab.',
        'de': 'Von {name} ist kein Image veröffentlicht (seine Lizenz verbietet es): Hinzufügen baut es auf {host} aus seinem Quelltext, nachdem Sie die {terms} ({url}) akzeptiert haben. Das dauert Minuten und braucht mehrere GB Platz; die Ausgabe steht in einem Terminal-Tab.'},
    'Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the software from its publisher.': {
        'en': 'Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes and downloads the software from its publisher.',
        'de': 'Gebaut auf {host} aus {repository}, Commit {commit}, {path} (SHA-256 des Quellarchivs {sha256}); UNSIGNIERT: niemand hat das hier gebaute Image signiert. Der Bau dauert Minuten und lädt die Software von ihrem Herausgeber herunter.'},
    'Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes (the software is downloaded from its publisher); its output is in a terminal tab.': {
        'en': 'Built on {host} from {repository}, commit {commit}, {path} (source archive SHA-256 {sha256}); UNSIGNED: nobody signed the image built here. The build takes minutes (the software is downloaded from its publisher); its output is in a terminal tab.',
        'de': 'Gebaut auf {host} aus {repository}, Commit {commit}, {path} (SHA-256 des Quellarchivs {sha256}); UNSIGNIERT: niemand hat das hier gebaute Image signiert. Der Bau dauert Minuten (die Software wird von ihrem Herausgeber heruntergeladen); seine Ausgabe steht in einem Terminal-Tab.'},
    '{entry} has no signed image in its catalog yet. Build it on {host} from its reviewed source and add it UNSIGNED?': {
        'en': '{entry} has no signed image in its catalog yet. Build it on {host} from its reviewed source and add it UNSIGNED?',
        'de': '{entry} hat in seinem Katalog noch kein signiertes Image. Ihn auf {host} aus seinem geprüften Quelltext bauen und UNSIGNIERT hinzufügen?'},
    'The MCP server {name}': {
        'en': 'The MCP server {name}',
        'de': 'Der MCP-Server {name}'},
    'Reading what building {name} would build…': {
        'en': 'Reading what building {name} would build…',
        'de': 'Lese, was der Bau von {name} bauen würde…'},
    'Build {name} on {host}': {
        'en': 'Build {name} on {host}',
        'de': '{name} auf {host} bauen'},
    '{name} is being built already.': {
        'en': '{name} is being built already.',
        'de': '{name} wird schon gebaut.'},
    'Building {name}: its output is in the terminal tab; the list is read again when it ends.': {
        'en': 'Building {name}: its output is in the terminal tab; the list is read again when it ends.',
        'de': '{name} wird gebaut: die Ausgabe steht im Terminal-Tab; die Liste wird am Ende neu gelesen.'},
    'build {name}': {
        'en': 'build {name}',
        'de': '{name} bauen'},
    '{name} built and added: it is in the list above; use it with --mcp {local}.': {
        'en': '{name} built and added: it is in the list above; use it with --mcp {local}.',
        'de': '{name} gebaut und hinzugefügt: es steht in der Liste oben; nutzen Sie es mit --mcp {local}.'},
    '{name} was not built (exit status {status}): see the terminal tab.': {
        'en': '{name} was not built (exit status {status}): see the terminal tab.',
        'de': '{name} wurde nicht gebaut (Exit-Status {status}): siehe den Terminal-Tab.'},
    '{name} was not built: what would be built could not be read: {error}': {
        'en': '{name} was not built: what would be built could not be read: {error}',
        'de': '{name} wurde nicht gebaut: was gebaut würde, war nicht lesbar: {error}'},
    'What building {name} would build could not be read: {error}': {
        'en': 'What building {name} would build could not be read: {error}',
        'de': 'Was der Bau von {name} bauen würde, war nicht lesbar: {error}'},
    '{name} was not built: its license terms were not accepted.': {
        'en': '{name} was not built: its license terms were not accepted.',
        'de': '{name} wurde nicht gebaut: die Lizenzbedingungen wurden nicht akzeptiert.'},
    '{name} was not built: not confirmed.': {
        'en': '{name} was not built: not confirmed.',
        'de': '{name} wurde nicht gebaut: nicht bestätigt.'},
    'build here': {
        'en': 'build here',
        'de': 'hier bauen'},
    'Licence terms of {what}': {
        'en': 'Licence terms of {what}',
        'de': 'Lizenzbedingungen von {what}'},
    '{what} is under the {name}.\n\n{summary}\n\nThe full text: {full}\n\n{building}Accept these terms? Your acceptance is kept once for your user in {where} (not per start); with it the server is built on this machine and given the variable {variable}={value}. Cancel builds and adds nothing.': {
        'en': '{what} is under the {name}.\n\n{summary}\n\nThe full text: {full}\n\n{building}Accept these terms? Your acceptance is kept once for your user in {where} (not per start); with it the server is built on this machine and given the variable {variable}={value}. Cancel builds and adds nothing.',
        'de': '{what} steht unter den {name}.\n\n{summary}\n\nDer volle Text: {full}\n\n{building}Diese Bedingungen akzeptieren? Ihre Zustimmung wird einmal für Ihren Benutzer in {where} gespeichert (nicht pro Start); damit wird der Server auf diesem Rechner gebaut und bekommt die Variable {variable}={value}. Abbrechen baut und fügt nichts hinzu.'},
    # == a start promised to go on after its preparation: it does, or why not is said (2026-11-27) ==
    'the start on this computer': {
        'en': 'the start on this computer',
        'de': 'der Start auf diesem Rechner'},
    'the start on {host}': {
        'en': 'the start on {host}',
        'de': 'der Start auf {host}'},
    'the start': {
        'en': 'the start',
        'de': 'der Start'},
    'its options were changed meanwhile, so it does not start by itself.': {
        'en': 'its options were changed meanwhile, so it does not start by itself.',
        'de': 'Seine Optionen wurden inzwischen geändert, darum startet er nicht von selbst.'},
    'Start it now': {
        'en': 'Start it now',
        'de': 'Jetzt starten'},
    'the page shows another start now. Show this one again and press Start: {start}.': {
        'en': 'the page shows another start now. Show this one again and press Start: {start}.',
        'de': 'Die Seite zeigt jetzt einen anderen Start. Zeigen Sie diesen wieder an und drücken Sie Start: {start}.'},
    'The start went on in a tab of its own: {title}.': {
        'en': 'The start went on in a tab of its own: {title}.',
        'de': 'Der Start ging in einem eigenen Tab weiter: {title}.'},
    'Made for the start: {made}. Not started: {why}': {
        'en': 'Made for the start: {made}. Not started: {why}',
        'de': 'Für den Start angelegt: {made}. Nicht gestartet: {why}'},
    'Not started, although its preparation ended well.': {
        'en': 'Not started, although its preparation ended well.',
        'de': 'Nicht gestartet, obwohl seine Vorbereitung gelang.'},
    'a question is open': {
        'en': 'a question is open',
        'de': 'eine Frage ist offen'},
    'a read in the background': {
        'en': 'a read in the background',
        'de': 'ein Lesevorgang im Hintergrund'},
    'it still waits after {minutes} minutes: {what}': {
        'en': 'it still waits after {minutes} minutes: {what}',
        'de': 'Er wartet nach {minutes} Minuten noch: {what}'},
    'it stopped before its terminal opened, and nothing said why (a fault of the app: the log window has each step).': {
        'en': 'it stopped before its terminal opened, and nothing said why (a fault of the app: the log window has each step).',
        'de': 'Er hielt an, bevor sich sein Terminal öffnete, ohne dass ein Grund genannt wurde (ein Fehler der App: Das Protokollfenster zeigt jeden Schritt).'},
    'Made for the start: {made}. One more is needed:': {
        'en': 'Made for the start: {made}. One more is needed:',
        'de': 'Für den Start angelegt: {made}. Es fehlt noch:'},
    'the start goes on in a tab of its own; if it cannot, the line above says why': {
        'en': 'the start goes on in a tab of its own; if it cannot, the line above says why',
        'de': 'der Start geht in einem eigenen Tab weiter; wenn nicht, sagt die Zeile darüber, warum'},
    'the login of {agents}': {
        'en': 'the login of {agents}',
        'de': 'die Anmeldung von {agents}'},
    'the board without a folder': {
        'en': 'the board without a folder',
        'de': 'das Board ohne Ordner'},
    'the board without a folder on {host}': {
        'en': 'the board without a folder on {host}',
        'de': 'das Board ohne Ordner auf {host}'},
    'the board of {folder}': {
        'en': 'the board of {folder}',
        'de': 'das Board von {folder}'},
    'the board of {folder} on {host}': {
        'en': 'the board of {folder} on {host}',
        'de': 'das Board von {folder} auf {host}'},
    "the launcher's check of the board": {
        'en': "the launcher's check of the board",
        'de': 'die Prüfung des Boards durch den Launcher'},
    'your images being read': {
        'en': 'your images being read',
        'de': 'das Lesen Ihrer Images'},
    "team start's check of the team": {
        'en': "team start's check of the team",
        'de': 'die Prüfung des Teams durch team start'},
    'the board was changed while {what}: press Start to start it as it is now.': {
        'en': 'the board was changed while {what}: press Start to start it as it is now.',
        'de': 'Das Board wurde geändert, während {what}: Drücken Sie Start, um es so zu starten, wie es jetzt ist.'},
    "the launcher's check ran": {
        'en': "the launcher's check ran",
        'de': 'der Launcher prüfte'},
    'your images were read': {
        'en': 'your images were read',
        'de': 'Ihre Images gelesen wurden'},
    # == the Operator's left bar folds away whole (2026-11-27) ==
    'Menu': {
        'en': 'Menu',
        'de': 'Menü'},
    'Left bar': {
        'en': 'Left bar',
        'de': 'Linke Leiste'},
    'Fold the left bar away, or bring it back ({keys}): the panes take its room - kept for this sandbox': {
        'en': 'Fold the left bar away, or bring it back ({keys}): the panes take its room - kept for this sandbox',
        'de': 'Die linke Leiste einklappen oder zurückholen ({keys}): Die Bereiche nehmen ihren Platz ein - für diese Sandbox gemerkt'},
    # == a browser or a service for a running start, asked first (2026-11-27) ==
    "The browser's image is not built on this machine yet. Build it now (some minutes, in a terminal tab), then start the browser?": {
        'en': "The browser's image is not built on this machine yet. Build it now (some minutes, in a terminal tab), then start the browser?",
        'de': 'Das Image des Browsers ist auf diesem Rechner noch nicht gebaut. Jetzt bauen (einige Minuten, in einem Terminal-Tab) und dann den Browser starten?'},
    'Start the browser of {name} with the agent driving it? Whatever you sign in to there, the agent can use.': {
        'en': 'Start the browser of {name} with the agent driving it? Whatever you sign in to there, the agent can use.',
        'de': 'Den Browser von {name} starten, den der Agent steuert? Worin Sie sich dort anmelden, das kann der Agent nutzen.'},
    "Add the service {service} beside {name} now? Its container runs on the agent's network, and the agent reaches it by its name.": {
        'en': "Add the service {service} beside {name} now? Its container runs on the agent's network, and the agent reaches it by its name.",
        'de': 'Den Service {service} jetzt neben {name} hinzufügen? Sein Container läuft im Netz des Agenten, und der Agent erreicht ihn über seinen Namen.'},
    # == MCP targets: a server reached at its endpoint (merge with 0.2.24) ==
    'Reached at its endpoint: no container of it runs here, so it has no network of its own; the relay reaches exactly that address and port.': {
        'en': 'Reached at its endpoint: no container of it runs here, so it has no network of its own; the relay reaches exactly that address and port.',
        'de': 'An seinem Endpunkt erreicht: Hier läuft kein Container davon, also hat er kein eigenes Netzwerk; das Relay erreicht genau diese Adresse und diesen Port.'},
    # == MCP properties: an endpoint server offers no limits, folders, variables or VPN (review 0.2.92 app2 r1) ==
    'Reached at its endpoint: no container of it runs here, so limits, folders, variables and a VPN do not apply.': {
        'en': 'Reached at its endpoint: no container of it runs here, so limits, folders, variables and a VPN do not apply.',
        'de': 'An seinem Endpunkt erreicht: Hier läuft kein Container davon, also gelten Limits, Ordner, Variablen und ein VPN nicht.'},
    # == MCP targets: the address you gave it, released (2026-11-27) ==
    'Release {targets}, the address you gave it': {
        'en': 'Release {targets}, the address you gave it',
        'de': '{targets} freigeben, die Adresse, die Sie ihm gegeben haben'},
    'Release {targets}, the addresses you gave it': {
        'en': 'Release {targets}, the addresses you gave it',
        'de': '{targets} freigeben, die Adressen, die Sie ihm gegeben haben'},
    'It reaches only what you release; a private address reaches that address and port of your network, nothing else of it (--allow-given)': {
        'en': 'It reaches only what you release; a private address reaches that address and port of your network, nothing else of it (--allow-given)',
        'de': 'Er erreicht nur, was Sie freigeben; eine private Adresse erreicht diese Adresse und diesen Port Ihres Netzwerks, sonst nichts davon (--allow-given)'},
    # == MCP servers reach only us and the targets you released (2026-11-27): targets, Release a target… ==
    'targets (only what you release)': {
        'en': 'targets (only what you release)',
        'de': 'targets (nur, was Sie freigeben)'},
    'A name with a dot and a TCP port, like gitea.example.org:443.': {
        'en': 'A name with a dot and a TCP port, like gitea.example.org:443.',
        'de': 'Ein Name mit Punkt und ein TCP-Port, etwa gitea.example.org:443.'},
    'A network, like 192.168.1.0/24 (one address: 192.168.1.33/32); never every address.': {
        'en': 'A network, like 192.168.1.0/24 (one address: 192.168.1.33/32); never every address.',
        'de': 'Ein Netzwerk, etwa 192.168.1.0/24 (eine Adresse: 192.168.1.33/32); nie alle Adressen.'},
    'Address and TCP port': {
        'en': 'Address and TCP port',
        'de': 'Adresse und TCP-Port'},
    'Name and TCP port': {
        'en': 'Name and TCP port',
        'de': 'Name und TCP-Port'},
    'An address and TCP port, like 192.168.1.33:27042 ([fd00::7]:8080 for IPv6).': {
        'en': 'An address and TCP port, like 192.168.1.33:27042 ([fd00::7]:8080 for IPv6).',
        'de': 'Eine Adresse und ein TCP-Port, etwa 192.168.1.33:27042 ([fd00::7]:8080 für IPv6).'},
    'It does not run: what you release is kept in its definition.': {
        'en': 'It does not run: what you release is kept in its definition.',
        'de': 'Er läuft nicht: Was Sie freigeben, wird in seiner Definition behalten.'},
    'Keep it for every start (--keep)': {
        'en': 'Keep it for every start (--keep)',
        'de': 'Für jeden Start behalten (--keep)'},
    'Not released: {reason}': {
        'en': 'Not released: {reason}',
        'de': 'Nicht freigegeben: {reason}'},
    'Release a target for {name} on {host}': {
        'en': 'Release a target for {name} on {host}',
        'de': 'Ziel für {name} auf {host} freigeben'},
    'Release a target for {name}': {
        'en': 'Release a target for {name}',
        'de': 'Ziel für {name} freigeben'},
    'Release': {
        'en': 'Release',
        'de': 'Freigeben'},
    "The server reaches only what you release (a cloud's metadata service only as you name it, with a warning). A running server reaches it within a second, until it stops; Keep puts it into its definition for every start.": {
        'en': "The server reaches only what you release (a cloud's metadata service only as you name it, with a warning). A running server reaches it within a second, until it stops; Keep puts it into its definition for every start.",
        'de': 'Der Server erreicht nur, was Sie freigeben (den Metadatendienst einer Cloud nur so, wie Sie ihn nennen, mit Warnung). Ein laufender Server erreicht es binnen einer Sekunde, bis er stoppt; Behalten schreibt es für jeden Start in seine Definition.'},
    "Warning: {target} is a cloud's metadata service: the server can take this host's cloud credentials there (its instance role, tokens).": {
        'en': "Warning: {target} is a cloud's metadata service: the server can take this host's cloud credentials there (its instance role, tokens).",
        'de': 'Warnung: {target} ist der Metadatendienst einer Cloud: der Server kann dort die Cloud-Zugangsdaten dieses Rechners nehmen (seine Instanzrolle, Tokens).'},
    "Warning: {target} holds a cloud's metadata service: the server can take this host's cloud credentials there (its instance role, tokens).": {
        'en': "Warning: {target} holds a cloud's metadata service: the server can take this host's cloud credentials there (its instance role, tokens).",
        'de': 'Warnung: {target} enthält den Metadatendienst einer Cloud: der Server kann dort die Cloud-Zugangsdaten dieses Rechners nehmen (seine Instanzrolle, Tokens).'},
    "Warning: {target} is a cloud's metadata service: the sandbox can take this host's cloud credentials there (its instance role, tokens).": {
        'en': "Warning: {target} is a cloud's metadata service: the sandbox can take this host's cloud credentials there (its instance role, tokens).",
        'de': 'Warnung: {target} ist der Metadatendienst einer Cloud: die Sandbox kann dort die Cloud-Zugangsdaten dieses Rechners nehmen (seine Instanzrolle, Tokens).'},
    "Warning: {target} holds a cloud's metadata service: the sandbox can take this host's cloud credentials there (its instance role, tokens).": {
        'en': "Warning: {target} holds a cloud's metadata service: the sandbox can take this host's cloud credentials there (its instance role, tokens).",
        'de': 'Warnung: {target} enthält den Metadatendienst einer Cloud: die Sandbox kann dort die Cloud-Zugangsdaten dieses Rechners nehmen (seine Instanzrolle, Tokens).'},
    'Released while it runs': {
        'en': 'Released while it runs',
        'de': 'Freigegeben, solange er läuft'},
    'Release a target…': {
        'en': 'Release a target…',
        'de': 'Ziel freigeben…'},
    'Let the server reach an address, a name or a network you name: now, while it runs, and with Keep at every start (sandbox-ai mcp allow); what it was refused: Log…': {
        'en': 'Let the server reach an address, a name or a network you name: now, while it runs, and with Keep at every start (sandbox-ai mcp allow); what it was refused: Log…',
        'de': 'Den Server eine Adresse, einen Namen oder ein Netzwerk erreichen lassen, das Sie nennen: jetzt, während er läuft, und mit Behalten bei jedem Start (sandbox-ai mcp allow); was ihm verweigert wurde: Protokoll…'},
    'Released.': {
        'en': 'Released.',
        'de': 'Freigegeben.'},
    # == what runs and has an update (sandbox-ai outdated, mcp restart; 2026-11-25) ==
    'Restart {instances} of {name} with the image its definition names? Their open MCP connections end now (a tool call under way fails); the starts they serve reach the new image with their next connection (Claude Code: /mcp, Reconnect).': {
        'en': 'Restart {instances} of {name} with the image its definition names? Their open MCP connections end now (a tool call under way fails); the starts they serve reach the new image with their next connection (Claude Code: /mcp, Reconnect).',
        'de': '{instances} von {name} mit dem Image neu starten, das seine Definition nennt? Ihre offenen MCP-Verbindungen enden jetzt (ein laufender Werkzeugaufruf schlägt fehl); die Starts, denen sie dienen, erreichen das neue Image mit ihrer nächsten Verbindung (Claude Code: /mcp, Reconnect).'},
    'Restart the instances of the server selected that run an older image than its definition names (sandbox-ai mcp restart): their open MCP connections end, the starts reach the new image with their next connection': {
        'en': 'Restart the instances of the server selected that run an older image than its definition names (sandbox-ai mcp restart): their open MCP connections end, the starts reach the new image with their next connection',
        'de': 'Die Instanzen des gewählten Servers neu starten, die ein älteres Image laufen lassen, als seine Definition nennt (sandbox-ai mcp restart): ihre offenen MCP-Verbindungen enden, die Starts erreichen das neue Image mit ihrer nächsten Verbindung'},
    'Restarted: {names}.': {
        'en': 'Restarted: {names}.',
        'de': 'Neu gestartet: {names}.'},
    'Nothing restarted.': {
        'en': 'Nothing restarted.',
        'de': 'Nichts neu gestartet.'},
    'New updates': {
        'en': 'New updates',
        'de': 'Neue Updates'},
    'New updates: {count}': {
        'en': 'New updates: {count}',
        'de': 'Neue Updates: {count}'},
    'No instance of {name} runs an older image than its definition names.': {
        'en': 'No instance of {name} runs an older image than its definition names.',
        'de': 'Keine Instanz von {name} läuft mit einem älteren Image, als seine Definition nennt.'},
    'Not restarted: {reason}': {
        'en': 'Not restarted: {reason}',
        'de': 'Nicht neu gestartet: {reason}'},
    'Updated what runs here': {
        'en': 'Updated what runs here',
        'de': 'Aktualisiert, was hier läuft'},
    'runs an older image': {
        'en': 'runs an older image',
        'de': 'läuft mit einem älteren Image'},
    'Still on the image from before its update: {instances} ({runs}; its definition names {defined}). Restart takes the new one (sandbox-ai mcp restart {name}): its open MCP connections end, the starts reach the new image with their next connection.': {
        'en': 'Still on the image from before its update: {instances} ({runs}; its definition names {defined}). Restart takes the new one (sandbox-ai mcp restart {name}): its open MCP connections end, the starts reach the new image with their next connection.',
        'de': 'Noch mit dem Image von vor seinem Update: {instances} ({runs}; seine Definition nennt {defined}). Neu starten nimmt das neue (sandbox-ai mcp restart {name}): seine offenen MCP-Verbindungen enden, die Starts erreichen das neue Image mit ihrer nächsten Verbindung.'},
    'older instance': {
        'en': 'older instance',
        'de': 'ältere Instanz'},
    'toolchain': {
        'en': 'toolchain',
        'de': 'Toolchain'},
    'kind|image': {
        'en': 'kind|image',
        'de': 'Image'},
    'off - nothing by itself': {
        'en': 'off - nothing by itself',
        'de': 'off - nichts von selbst'},
    'notify - a notice (the default)': {
        'en': 'notify - a notice (the default)',
        'de': 'notify - ein Hinweis (die Voreinstellung)'},
    'ask - also the question: update now?': {
        'en': 'ask - also the question: update now?',
        'de': 'ask - auch die Frage: jetzt aktualisieren?'},
    'auto - taken in the update window when nothing uses it': {
        'en': 'auto - taken in the update window when nothing uses it',
        'de': 'auto - im Update-Fenster genommen, wenn nichts es nutzt'},
    'as the catalogs were read {when}': {
        'en': 'as the catalogs were read {when}',
        'de': 'so, wie die Kataloge am {when} gelesen wurden'},
    'the catalogs were not read yet: Check now reads them': {
        'en': 'the catalogs were not read yet: Check now reads them',
        'de': 'die Kataloge wurden noch nicht gelesen: Jetzt prüfen liest sie'},
    'Nothing outdated; {read}.': {
        'en': 'Nothing outdated; {read}.',
        'de': 'Nichts veraltet; {read}.'},
    '{count} outdated; {read}:': {
        'en': '{count} outdated; {read}:',
        'de': '{count} veraltet; {read}:'},
    'Update all…': {
        'en': 'Update all…',
        'de': 'Alle aktualisieren…'},
    'Update everything…': {
        'en': 'Update everything…',
        'de': 'Alles aktualisieren…'},
    'Update everything': {
        'en': 'Update everything',
        'de': 'Alles aktualisieren'},
    'Also on these hosts': {
        'en': 'Also on these hosts',
        'de': 'Auch auf diesen Hosts'},
    'Newest agent releases': {
        'en': 'Newest agent releases',
        'de': 'Neueste Agenten-Releases'},
    'Claude Code, Codex, OpenCode and team at the newest npm release instead of the one sandbox-ai reviewed (sandbox-ai build --newest)': {
        'en': 'Claude Code, Codex, OpenCode and team at the newest npm release instead of the one sandbox-ai reviewed (sandbox-ai build --newest)',
        'de': 'Claude Code, Codex, OpenCode und team im neuesten npm-Release statt in dem, das sandbox-ai geprüft hat (sandbox-ai build --newest)'},
    'Reading what is here…': {
        'en': 'Reading what is here…',
        'de': 'Lese, was hier ist…'},
    'Restart them': {
        'en': 'Restart them',
        'de': 'Neu starten'},
    'Updating everything…': {
        'en': 'Updating everything…',
        'de': 'Aktualisiere alles…'},
    'Left on their older image: {list}': {
        'en': 'Left on their older image: {list}',
        'de': 'Bleiben auf ihrem älteren Image: {list}'},
    'Restarting: {list}': {
        'en': 'Restarting: {list}',
        'de': 'Neustart läuft: {list}'},
    'These still run an older image: {list}. Restart them now?': {
        'en': 'These still run an older image: {list}. Restart them now?',
        'de': 'Diese laufen noch mit einem älteren Image: {list}. Jetzt neu starten?'},
    'Not restarted: {list}': {
        'en': 'Not restarted: {list}',
        'de': 'Nicht neu gestartet: {list}'},
    'Restarted: {list}': {
        'en': 'Restarted: {list}',
        'de': 'Neu gestartet: {list}'},
    'Failed: {list}': {
        'en': 'Failed: {list}',
        'de': 'Fehlgeschlagen: {list}'},
    'Updated: {list}': {
        'en': 'Updated: {list}',
        'de': 'Aktualisiert: {list}'},
    'Left: {list}': {
        'en': 'Left: {list}',
        'de': 'Ausgelassen: {list}'},
    'Nothing needed an update.': {
        'en': 'Nothing needed an update.',
        'de': 'Nichts brauchte ein Update.'},
    'sandbox-ai: {what}': {
        'en': 'sandbox-ai: {what}',
        'de': 'sandbox-ai: {what}'},
    '{kind} {name} ({what})': {
        'en': '{kind} {name} ({what})',
        'de': '{kind} {name} ({what})'},
    '{label}: {why} (used by {names})': {
        'en': '{label}: {why} (used by {names})',
        'de': '{label}: {why} (genutzt von {names})'},
    'Not read: {problem}': {
        'en': 'Not read: {problem}',
        'de': 'Nicht gelesen: {problem}'},
    'Not rebuilt: {list}': {
        'en': 'Not rebuilt: {list}',
        'de': 'Nicht neu gebaut: {list}'},
    'Running on an image that changes: {list}': {
        'en': 'Running on an image that changes: {list}',
        'de': 'Laufen mit einem Image, das sich ändert: {list}'},
    'image {name}': {
        'en': 'image {name}',
        'de': 'Image {name}'},
    'not built here': {
        'en': 'not built here',
        'de': 'hier nicht gebaut'},
    'sandbox-ai builds it from other files now': {
        'en': 'sandbox-ai builds it from other files now',
        'de': 'sandbox-ai baut es jetzt aus anderen Dateien'},
    'its base image was rebuilt': {
        'en': 'its base image was rebuilt',
        'de': 'sein Basis-Image wurde neu gebaut'},
    'its extension changed': {
        'en': 'its extension changed',
        'de': 'seine Erweiterung hat sich geändert'},
    'always the newest browser': {
        'en': 'always the newest browser',
        'de': 'immer der neueste Browser'},
    'built again (unchanged layers are reused)': {
        'en': 'built again (unchanged layers are reused)',
        'de': 'neu gebaut (unveränderte Schichten werden wiederverwendet)'},
    'the newest release (--newest)': {
        'en': 'the newest release (--newest)',
        'de': 'das neueste Release (--newest)'},
    'the newest releases (--newest)': {
        'en': 'the newest releases (--newest)',
        'de': 'die neuesten Releases (--newest)'},
    'its patches or pinned build changed': {
        'en': 'its patches or pinned build changed',
        'de': 'seine Patches oder sein festgelegter Build haben sich geändert'},
    'its extension has errors (sandbox-ai images check)': {
        'en': 'its extension has errors (sandbox-ai images check)',
        'de': 'seine Erweiterung hat Fehler (sandbox-ai images check)'},
    'no Podman here: no images': {
        'en': 'no Podman here: no images',
        'de': 'kein Podman hier: keine Images'},
    'its sandbox-ai is updated first; what it runs is looked at after that': {
        'en': 'its sandbox-ai is updated first; what it runs is looked at after that',
        'de': 'sein sandbox-ai wird zuerst aktualisiert; was dort läuft, wird danach angesehen'},
    'Reading the MCP servers of {host}…': {
        'en': 'Reading the MCP servers of {host}…',
        'de': 'Die MCP-Server von {host} werden gelesen…'},
    'The MCP servers of {host} could not be read: type a name, or open this again in a minute': {
        'en': 'The MCP servers of {host} could not be read: type a name, or open this again in a minute',
        'de': 'Die MCP-Server von {host} konnten nicht gelesen werden: Namen eintippen oder dies in einer Minute noch einmal öffnen'},
    'No MCP server yet: the MCP servers page adds one': {
        'en': 'No MCP server yet: the MCP servers page adds one',
        'de': 'Noch kein MCP-Server: Die Seite MCP-Server fügt einen hinzu'},
    'Rename tab…': {
        'en': 'Rename tab…',
        'de': 'Tab umbenennen…'},
    "Changes only this tab's title: not a session the app knows (see Sessions)": {
        'en': "Changes only this tab's title: not a session the app knows (see Sessions)",
        'de': 'Ändert nur den Titel dieses Tabs: keine Sitzung, die die App kennt (siehe Sitzungen)'},
    'Reading the catalogs…': {
        'en': 'Reading the catalogs…',
        'de': 'Die Kataloge werden gelesen…'},
    'Updating…': {
        'en': 'Updating…',
        'de': 'Wird aktualisiert…'},
    'What runs here: MCP servers, toolchains, images': {
        'en': 'What runs here: MCP servers, toolchains, images',
        'de': 'Was hier läuft: MCP-Server, Toolchains, Images'},
    'Update mode of {what}': {
        'en': 'Update mode of {what}',
        'de': 'Update-Modus von {what}'},
    'Read the catalogs now (each signature checked): sandbox-ai outdated --refresh': {
        'en': 'Read the catalogs now (each signature checked): sandbox-ai outdated --refresh',
        'de': 'Die Kataloge jetzt lesen (jede Signatur geprüft): sandbox-ai outdated --refresh'},
    'Could not read what is outdated: {error}': {
        'en': 'Could not read what is outdated: {error}',
        'de': 'Was veraltet ist, konnte nicht gelesen werden: {error}'},
    "Take these updates now: {list}? MCP servers get the newer image their catalog pins, toolchains the newest version of their line (each signature checked again); a running instance keeps its old image until it is restarted (the MCP page's Restart).": {
        'en': "Take these updates now: {list}? MCP servers get the newer image their catalog pins, toolchains the newest version of their line (each signature checked again); a running instance keeps its old image until it is restarted (the MCP page's Restart).",
        'de': 'Diese Updates jetzt nehmen: {list}? MCP-Server bekommen das neuere Image, das ihr Katalog pinnt, Toolchains die neueste Version ihrer Linie (jede Signatur erneut geprüft); eine laufende Instanz behält ihr altes Image, bis sie neu gestartet wird (Neu starten auf der MCP-Seite).'},
    '{what}: {mode}': {
        'en': '{what}: {mode}',
        'de': '{what}: {mode}'},
    'Set the update mode of what runs here: {list}? auto takes a signed update in the update window when nothing uses it (never in the security modes high and paranoid).': {
        'en': 'Set the update mode of what runs here: {list}? auto takes a signed update in the update window when nothing uses it (never in the security modes high and paranoid).',
        'de': 'Den Update-Modus dessen setzen, was hier läuft: {list}? auto nimmt ein signiertes Update im Update-Fenster, wenn nichts es nutzt (nie in den Sicherheitsmodi high und paranoid).'},
    'outdated: {count}': {
        'en': 'outdated: {count}',
        'de': 'veraltet: {count}'},
    "sandbox-ai's Containerfile changed: rebuild": {
        'en': "sandbox-ai's Containerfile changed: rebuild",
        'de': 'Containerfile von sandbox-ai geändert: neu bauen'},
    '{count} to rebuild for this sandbox-ai version': {
        'en': '{count} to rebuild for this sandbox-ai version',
        'de': '{count} für diese sandbox-ai-Version neu zu bauen'},
    # == MCP check (2026-11-25): Check, Check all, the Check column ==
    'Check all': {
        'en': 'Check all',
        'de': 'Alle prüfen'},
    'Start each server selected as a start would, ask it for its tools and stop it again (sandbox-ai mcp check): ok, or why it failed and the fix': {
        'en': 'Start each server selected as a start would, ask it for its tools and stop it again (sandbox-ai mcp check): ok, or why it failed and the fix',
        'de': 'Startet jeden ausgewählten Server wie ein Start, fragt ihn nach seinen Werkzeugen und stoppt ihn wieder (sandbox-ai mcp check): ok, oder warum er fehlschlug und die Abhilfe'},
    'Check every server of the host shown (sandbox-ai mcp check --all): one after the other, a few seconds each': {
        'en': 'Check every server of the host shown (sandbox-ai mcp check --all): one after the other, a few seconds each',
        'de': 'Prüft jeden Server des gezeigten Hosts (sandbox-ai mcp check --all): einen nach dem anderen, je ein paar Sekunden'},
    'ok, {count} tools, {seconds} s': {
        'en': 'ok, {count} tools, {seconds} s',
        'de': 'ok, {count} Werkzeuge, {seconds} s'},
    'skipped': {
        'en': 'skipped',
        'de': 'übersprungen'},
    'failed: {reason}': {
        'en': 'failed: {reason}',
        'de': 'fehlgeschlagen: {reason}'},
    'Checking {names}…': {
        'en': 'Checking {names}…',
        'de': '{names} wird geprüft…'},
    'every server': {
        'en': 'every server',
        'de': 'jeden Server'},
    '{ok} of {count} ok': {
        'en': '{ok} of {count} ok',
        'de': '{ok} von {count} ok'},
    'failed: {names}': {
        'en': 'failed: {names}',
        'de': 'fehlgeschlagen: {names}'},
    'Its log: {path}': {
        'en': 'Its log: {path}',
        'de': 'Sein Protokoll: {path}'},
    'Test all…': {
        'en': 'Test all…',
        'de': 'Alle testen…'},
    'Really start the servers selected, speak MCP to them and stop them again (sandbox-ai mcp selftest): ok, or why it failed and the fix': {
        'en': 'Really start the servers selected, speak MCP to them and stop them again (sandbox-ai mcp selftest): ok, or why it failed and the fix',
        'de': 'Startet die ausgewählten Server wirklich, spricht MCP mit ihnen und stoppt sie wieder (sandbox-ai mcp selftest): ok, oder warum es fehlschlug und die Abhilfe'},
    'Test every server of the host shown for real (sandbox-ai mcp selftest): each is started, asked for its tools and stopped again, up to 90 s each': {
        'en': 'Test every server of the host shown for real (sandbox-ai mcp selftest): each is started, asked for its tools and stopped again, up to 90 s each',
        'de': 'Testet jeden Server des gezeigten Hosts wirklich (sandbox-ai mcp selftest): jeder wird gestartet, nach seinen Werkzeugen gefragt und wieder gestoppt, höchstens 90 s je Server'},
    'Testing {names}…': {
        'en': 'Testing {names}…',
        'de': '{names} wird getestet…'},
    'Test of the MCP servers': {
        'en': 'Test of the MCP servers',
        'de': 'Test der MCP-Server'},
    'Update sandbox-ai on {host}: it does not know sandbox-ai mcp selftest yet': {
        'en': 'Update sandbox-ai on {host}: it does not know sandbox-ai mcp selftest yet',
        'de': 'sandbox-ai auf {host} aktualisieren: dort kennt es sandbox-ai mcp selftest noch nicht'},
    # == Host sets (2026-11-24) ==
    'Host sets': {
        'en': 'Host sets',
        'de': 'Host-Sets'},
    # == Network proposals A, D, F (2026-11-24): host sets, --allow-net, Git logins and API keys from Credentials ==
    'Give the Git login for {url} ({where}) to {run} until it ends, at once?\n\nIts connection proxy logs in with it on the wire from now on (clone, fetch, push); the token does not enter the sandbox, and where the run already has a login for that server, this one is used.': {
        'en': 'Give the Git login for {url} ({where}) to {run} until it ends, at once?\n\nIts connection proxy logs in with it on the wire from now on (clone, fetch, push); the token does not enter the sandbox, and where the run already has a login for that server, this one is used.',
        'de': 'Den Git-Login für {url} ({where}) sofort an {run} übergeben, bis er endet?\n\nSein Verbindungs-Proxy meldet sich ab jetzt auf der Leitung damit an (clone, fetch, push); das Token kommt nicht in die Sandbox, und wo der Lauf für diesen Server schon einen Login hat, gilt dieser.'},
    'secret {name}': {
        'en': 'secret {name}',
        'de': 'Geheimnis {name}'},
    'variable {name}': {
        'en': 'variable {name}',
        'de': 'Variable {name}'},
    'file {name}': {
        'en': 'file {name}',
        'de': 'Datei {name}'},
    'Where its token is': {
        'en': 'Where its token is',
        'de': 'Wo sein Token liegt'},
    'Give a Git login': {
        'en': 'Give a Git login',
        'de': 'Einen Git-Login übergeben'},
    'Give a Git login on {host}': {
        'en': 'Give a Git login on {host}',
        'de': 'Einen Git-Login auf {host} übergeben'},
    'A login not in the list: name its server and where its token is - never the token. The sandbox to give it to is chosen next.': {
        'en': 'A login not in the list: name its server and where its token is - never the token. The sandbox to give it to is chosen next.',
        'de': 'Ein Login, der nicht in der Liste steht: Nennen Sie seinen Server und wo sein Token liegt - nie das Token. Die Sandbox, die ihn bekommt, wählen Sie danach.'},
    'Gives the login to a sandbox that already runs (sandbox-ai git-logins give RUN URL --secret NAME): its connection proxy logs in with it, the token never enters the sandbox. Sandboxes started later get it anyway. No login chosen: one whose token is in a variable, a secret or a file': {
        'en': 'Gives the login to a sandbox that already runs (sandbox-ai git-logins give RUN URL --secret NAME): its connection proxy logs in with it, the token never enters the sandbox. Sandboxes started later get it anyway. No login chosen: one whose token is in a variable, a secret or a file',
        'de': 'Gibt den Login einer Sandbox, die schon läuft (sandbox-ai git-logins give LAUF URL --secret NAME): ihr Verbindungs-Proxy meldet sich damit an, das Token kommt nie in die Sandbox. Später gestartete Sandboxen bekommen ihn ohnehin. Kein Login gewählt: einer, dessen Token in einer Variable, einem Geheimnis oder einer Datei liegt'},
    'Addresses or networks, every port (--allow-net)': {
        'en': 'Addresses or networks, every port (--allow-net)',
        'de': 'Adressen oder Netze, jeder Port (--allow-net)'},
    'Git login or API key…': {
        'en': 'Git login or API key…',
        'de': 'Git-Login oder API-Schlüssel…'},
    'Given from Credentials: Git logins › Give to a running sandbox… (a stored login, or one from a variable, a secret or a file) and Secrets › Give to a running sandbox… (as an API key). Closes this dialog; what you typed here is kept.': {
        'en': 'Given from Credentials: Git logins › Give to a running sandbox… (a stored login, or one from a variable, a secret or a file) and Secrets › Give to a running sandbox… (as an API key). Closes this dialog; what you typed here is kept.',
        'de': 'Übergeben unter Zugangsdaten: Git-Logins › An laufende Sandbox übergeben… (ein gespeicherter Login oder einer aus einer Variable, einem Geheimnis oder einer Datei) und Geheimnisse › An laufende Sandbox übergeben… (als API-Schlüssel). Schließt diesen Dialog; was Sie hier eingegeben haben, bleibt erhalten.'},
    'Host sets (TCP/443)': {
        'en': 'Host sets (TCP/443)',
        'de': 'Host-Sets (TCP/443)'},
    # == MCP servers' network in the agents' words (2026-11-24) ==
    'egress-all (what its session may reach, asks for the rest)': {
        'en': 'egress-all (what its session may reach, asks for the rest)',
        'de': 'egress-all (was seine Sitzung erreichen darf, fragt beim Rest)'},
    'internet (the whole internet, not your LAN)': {
        'en': 'internet (the whole internet, not your LAN)',
        'de': 'internet (das ganze Internet, nicht Ihr LAN)'},
    'MCP server connection': {
        'en': 'MCP server connection',
        'de': 'Verbindung eines MCP-Servers'},
    'Let the MCP server {name} reach the whole internet, whatever the allow-list of the session that uses it says (internet)?': {
        'en': 'Let the MCP server {name} reach the whole internet, whatever the allow-list of the session that uses it says (internet)?',
        'de': 'Soll der MCP-Server {name} das ganze Internet erreichen, was auch immer die Allow-Liste der Sitzung sagt, die ihn nutzt (internet)?'},
    'Allow the internet': {
        'en': 'Allow the internet',
        'de': 'Das Internet erlauben'},
    'allowlist (only its hosts)': {
        'en': 'allowlist (only its hosts)',
        'de': 'allowlist (nur seine Hosts)'},
    'lan (the internet and your LAN; a warning)': {
        'en': 'lan (the internet and your LAN; a warning)',
        'de': 'lan (das Internet und Ihr LAN; mit Warnung)'},
    "lan: the server reaches your local network and this host (your router, printers, other machines' services), not only the internet; only the clouds' metadata service stays closed.": {
        'en': "lan: the server reaches your local network and this host (your router, printers, other machines' services), not only the internet; only the clouds' metadata service stays closed.",
        'de': 'lan: Der Server erreicht Ihr lokales Netzwerk und diesen Rechner (Ihren Router, Drucker, Dienste anderer Rechner), nicht nur das Internet; nur der Metadatendienst der Clouds bleibt zu.'},
    # == Approvals › Inspection › Allowed now: Untaint, Keep, Copy as text (2026-11-24) ==
    'Untrusted content: tainted since {since} by {what}': {
        'en': 'Untrusted content: tainted since {since} by {what}',
        'de': 'Nicht vertrauenswürdiger Inhalt: Taint seit {since} durch {what}'},
    'Copy as text': {
        'en': 'Copy as text',
        'de': 'Als Text kopieren'},
    'Copy what it may reach as text': {
        'en': 'Copy what it may reach as text',
        'de': 'Kopieren, was sie erreichen darf, als Text'},
    'Copy the whole list, as sandbox-ai net show prints it, to the clipboard': {
        'en': 'Copy the whole list, as sandbox-ai net show prints it, to the clipboard',
        'de': 'Die ganze Liste, wie sandbox-ai net show sie ausgibt, in die Zwischenablage kopieren'},
    'Choose one running sandbox above first.': {
        'en': 'Choose one running sandbox above first.',
        'de': 'Wählen Sie zuerst oben eine laufende Sandbox.'},
    'It is not tainted: no untrusted content entered it (or its taint was taken back).': {
        'en': 'It is not tainted: no untrusted content entered it (or its taint was taken back).',
        'de': 'Sie hat keinen Taint: Kein nicht vertrauenswürdiger Inhalt kam hinein (oder ihr Taint wurde aufgehoben).'},
    'Copied: what {run} may reach, as sandbox-ai net show prints it.': {
        'en': 'Copied: what {run} may reach, as sandbox-ai net show prints it.',
        'de': 'Kopiert: was {run} erreichen darf, wie sandbox-ai net show es ausgibt.'},
    'Not copied: {error}': {
        'en': 'Not copied: {error}',
        'de': 'Nicht kopiert: {error}'},
    # == The Approvals page in two tabs: Questions and Inspection (2026-11-24) ==
    'tab|Questions': {
        'en': 'tab|Questions',
        'de': 'Fragen'},
    'Inspection': {
        'en': 'Inspection',
        'de': 'Inspektion'},
    'What your sandboxes ask now, on every host: answer it here': {
        'en': 'What your sandboxes ask now, on every host: answer it here',
        'de': 'Was Ihre Sandboxen jetzt fragen, auf jedem Host: hier beantworten'},
    'One sandbox at a time: what it may reach and why, what it was given during the run, and what is remembered for the projects': {
        'en': 'One sandbox at a time: what it may reach and why, what it was given during the run, and what is remembered for the projects',
        'de': 'Eine Sandbox nach der anderen: was sie erreichen darf und warum, was sie während des Laufs bekam und was für die Projekte gemerkt ist'},
    # == Android as a toolchain and as a service: a license to accept, a service's devices (2026-11-24) ==
    "{name} {version} (built on the host first, from its publisher's downloads: the start offers it and asks for its licence)": {
        'en': "{name} {version} (built on the host first, from its publisher's downloads: the start offers it and asks for its licence)",
        'de': '{name} {version} (wird zuerst auf dem Host gebaut, aus den Downloads des Herausgebers: der Start bietet es an und fragt nach der Lizenz)'},
    '{by} publishes it under the {title} ({url}), which forbids passing it on.': {
        'en': '{by} publishes it under the {title} ({url}), which forbids passing it on.',
        'de': '{by} veröffentlicht es unter dem {title} ({url}); es verbietet die Weitergabe.'},
    'Licence': {
        'en': 'Licence',
        'de': 'Lizenz'},
    "{what} is built on this machine from its publisher's downloads. {said}\n\nsandbox-ai ships nothing of it: each file is fetched from its publisher, checked against sandbox-ai's signed pins and kept on this machine.\n\nDo you accept that licence?": {
        'en': "{what} is built on this machine from its publisher's downloads. {said}\n\nsandbox-ai ships nothing of it: each file is fetched from its publisher, checked against sandbox-ai's signed pins and kept on this machine.\n\nDo you accept that licence?",
        'de': '{what} wird auf diesem Rechner aus den Downloads des Herausgebers gebaut. {said}\n\nsandbox-ai liefert nichts davon mit: jede Datei wird vom Herausgeber geladen, gegen die signierten Pins von sandbox-ai geprüft und bleibt auf diesem Rechner.\n\nAkzeptieren Sie diese Lizenz?'},
    'Accept': {
        'en': 'Accept',
        'de': 'Akzeptieren'},
    'Do not accept': {
        'en': 'Do not accept',
        'de': 'Nicht akzeptieren'},
    "{name} {version} (built on this machine from its publisher's downloads first: a licence to accept)": {
        'en': "{name} {version} (built on this machine from its publisher's downloads first: a licence to accept)",
        'de': '{name} {version} (wird zuerst auf diesem Rechner aus den Downloads des Herausgebers gebaut: eine Lizenz ist zu akzeptieren)'},
    "It is built in the store first from {by}'s downloads ({size} MiB, each checked against the signed catalog's recipe); its licence is asked next.": {
        'en': "It is built in the store first from {by}'s downloads ({size} MiB, each checked against the signed catalog's recipe); its licence is asked next.",
        'de': 'Sie wird zuerst im Store aus den Downloads von {by} gebaut ({size} MiB, jeder gegen das Rezept des signierten Katalogs geprüft); nach ihrer Lizenz wird als Nächstes gefragt.'},
    'The toolchain {name}': {
        'en': 'The toolchain {name}',
        'de': 'Die Toolchain {name}'},
    'The service image {name}': {
        'en': 'The service image {name}',
        'de': 'Das Service-Image {name}'},
    'Service image {names}: not built - its licence was not accepted (sandbox-ai images build-image NAME --builtin NAME asks for it).': {
        'en': 'Service image {names}: not built - its licence was not accepted (sandbox-ai images build-image NAME --builtin NAME asks for it).',
        'de': 'Service-Image {names}: nicht gebaut - seine Lizenz wurde nicht akzeptiert (sandbox-ai images build-image NAME --builtin NAME fragt danach).'},
    "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on {host}. You are asked to accept that licence before it is built.": {
        'en': "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on {host}. You are asked to accept that licence before it is built.",
        'de': 'Es wird aus den Downloads von {by} gebaut, veröffentlicht unter dem {title} ({url}), das ihre Weitergabe verbietet: sandbox-ai liefert nichts davon mit, der Build lädt und prüft jede Datei auf {host}. Bevor es gebaut wird, werden Sie gefragt, ob Sie diese Lizenz akzeptieren.'},
    "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on this computer. You are asked to accept that licence before it is built.": {
        'en': "It is built from {by}'s downloads, published under the {title} ({url}), which forbids passing them on: sandbox-ai ships nothing of them, the build fetches and checks each file on this computer. You are asked to accept that licence before it is built.",
        'de': 'Es wird aus den Downloads von {by} gebaut, veröffentlicht unter dem {title} ({url}), das ihre Weitergabe verbietet: sandbox-ai liefert nichts davon mit, der Build lädt und prüft jede Datei auf diesem Rechner. Bevor es gebaut wird, werden Sie gefragt, ob Sie diese Lizenz akzeptieren.'},
    'Its service starts with what its Containerfile brings ({spec}); what you set here replaces it key by key.': {
        'en': 'Its service starts with what its Containerfile brings ({spec}); what you set here replaces it key by key.',
        'de': 'Sein Service startet mit dem, was sein Containerfile mitbringt ({spec}); was Sie hier setzen, ersetzt es Schlüssel für Schlüssel.'},
    'a device of this computer per line, for the service alone - never for the agent: a path under /dev or usb:VENDOR:PRODUCT (not in the security modes high and paranoid)': {
        'en': 'a device of this computer per line, for the service alone - never for the agent: a path under /dev or usb:VENDOR:PRODUCT (not in the security modes high and paranoid)',
        'de': 'ein Gerät dieses Rechners pro Zeile, nur für den Service - nie für den Agenten: ein Pfad unter /dev oder usb:VENDOR:PRODUCT (nicht in den Sicherheitsmodi high und paranoid)'},
    'Variables, secrets, data folders, devices': {
        'en': 'Variables, secrets, data folders, devices',
        'de': 'Variablen, Geheimnisse, Datenordner, Geräte'},
    # == Burp Suite as an MCP server: its mode and edition on the MCP page and the board (2026-11-25) ==
    'Burp': {
        'en': 'Burp',
        'de': 'Burp'},
    'Burp Suite {edition}': {
        'en': 'Burp Suite {edition}',
        'de': 'Burp Suite {edition}'},
    'Burp Suite (edition not known yet)': {
        'en': 'Burp Suite (edition not known yet)',
        'de': 'Burp Suite (Edition noch nicht bekannt)'},
    '{title}, container mode ({jar})': {
        'en': '{title}, container mode ({jar})',
        'de': '{title}, Container-Modus ({jar})'},
    '{title}, host mode ({where})': {
        'en': '{title}, host mode ({where})',
        'de': '{title}, Host-Modus ({where})'},
    'Burp extension…': {
        'en': 'Burp extension…',
        'de': 'Burp-Erweiterung…'},
    'Burp extension': {
        'en': 'Burp extension',
        'de': 'Burp-Erweiterung'},
    "Write the extension jar of the selected Burp server's signed image for your own Burp and show its path and SHA-256 (sandbox-ai mcp burp extension); in Burp: Extensions, Add, Java, that file, then its MCP tab": {
        'en': "Write the extension jar of the selected Burp server's signed image for your own Burp and show its path and SHA-256 (sandbox-ai mcp burp extension); in Burp: Extensions, Add, Java, that file, then its MCP tab",
        'de': 'Das Erweiterungs-Jar des signierten Images des gewählten Burp-Servers für Ihr eigenes Burp schreiben und Pfad und SHA-256 zeigen (sandbox-ai mcp burp extension); in Burp: Extensions, Add, Java, diese Datei, dann sein MCP-Tab'},
    '{path}\n\nSHA-256 {sha256}\nFrom {image}\n\nIn Burp: Extensions, Add, Extension type Java, this file; then its MCP tab: Enabled, Server host 127.0.0.1.': {
        'en': '{path}\n\nSHA-256 {sha256}\nFrom {image}\n\nIn Burp: Extensions, Add, Extension type Java, this file; then its MCP tab: Enabled, Server host 127.0.0.1.',
        'de': '{path}\n\nSHA-256 {sha256}\nAus {image}\n\nIn Burp: Extensions, Add, Extension type Java, diese Datei; dann sein MCP-Tab: Enabled, Server host 127.0.0.1.'},
    'your Burp on this host, reached at {endpoint}': {
        'en': 'your Burp on this host, reached at {endpoint}',
        'de': 'Ihr Burp auf diesem Host, erreicht unter {endpoint}'},
    # == An MCP server on a machine of yours (an endpoint entry: x64dbg in your Windows VM, 2026-11-26) ==
    'x64dbg (Windows debugger, in a VM of yours)': {
        'en': 'x64dbg (Windows debugger, in a VM of yours)',
        'de': 'x64dbg (Windows-Debugger, in einer VM von Ihnen)'},
    '{what} at {where}': {
        'en': '{what} at {where}',
        'de': '{what} unter {where}'},
    'on a machine of yours, reached at {endpoint}': {
        'en': 'on a machine of yours, reached at {endpoint}',
        'de': 'auf einem Rechner von Ihnen, erreicht unter {endpoint}'},
    # == The Install menu: a kind whose state is not known (2026-11-24) ==
    '{total}, state not known': {
        'en': '{total}, state not known',
        'de': '{total}, Zustand nicht bekannt'},
    # == The Install menu: what starts need, all, nothing or a part (2026-11-24) ==
    'Install everything…': {
        'en': 'Install everything…',
        'de': 'Alles installieren…'},
    'The checklist with everything ticked that is signed and not installed yet (sandbox-ai install --all): what it downloads and takes on disk is shown below; look, untick, then Install…': {
        'en': 'The checklist with everything ticked that is signed and not installed yet (sandbox-ai install --all): what it downloads and takes on disk is shown below; look, untick, then Install…',
        'de': 'Die Checkliste mit allem angekreuzt, was signiert und noch nicht installiert ist (sandbox-ai install --all): was es herunterlädt und auf der Platte belegt, steht darunter; ansehen, Haken entfernen, dann Installieren…'},
    'How the installation ended': {
        'en': 'How the installation ended',
        'de': 'Wie die Installation endete'},
    'What the ticked items cost, and the free room': {
        'en': 'What the ticked items cost, and the free room',
        'de': 'Was das Angekreuzte kostet, und der freie Platz'},
    'In a terminal…': {
        'en': 'In a terminal…',
        'de': 'In einem Terminal…'},
    '{count} to install: about {download} to download, about {disk} on disk': {
        'en': '{count} to install: about {download} to download, about {disk} on disk',
        'de': '{count} zu installieren: etwa {download} herunterzuladen, etwa {disk} auf der Platte'},
    '{count} to install: {download} to download, {disk} on disk': {
        'en': '{count} to install: {download} to download, {disk} on disk',
        'de': '{count} zu installieren: {download} herunterzuladen, {disk} auf der Platte'},
    ' (and {count} of unknown size)': {
        'en': ' (and {count} of unknown size)',
        'de': ' (und {count} von unbekannter Größe)'},
    "Podman's image store": {
        'en': "Podman's image store",
        'de': 'Podmans Image-Speicher'},
    'the toolchain store': {
        'en': 'the toolchain store',
        'de': 'der Toolchain-Speicher'},
    'Install these on {host}, one after the other, in the background? The progress is shown here; Cancel ends it, and what is installed stays.\n\n{list}': {
        'en': 'Install these on {host}, one after the other, in the background? The progress is shown here; Cancel ends it, and what is installed stays.\n\n{list}',
        'de': 'Diese auf {host} installieren, eines nach dem anderen, im Hintergrund? Der Fortschritt wird hier gezeigt; Abbrechen beendet es, und was installiert ist, bleibt.\n\n{list}'},
    'Installing on {host}…': {
        'en': 'Installing on {host}…',
        'de': 'Installation auf {host}…'},
    'It failed (exit {status}): see what sandbox-ai said above.': {
        'en': 'It failed (exit {status}): see what sandbox-ai said above.',
        'de': 'Es ist fehlgeschlagen (Exit {status}): siehe oben, was sandbox-ai gesagt hat.'},
    'Tick what to install. Each item runs its own command (build, mcp add, toolchain add) with its checks, in the background or in a terminal tab; only signed entries are offered. What is installed stays when you cancel: Install… again does the rest.': {
        'en': 'Tick what to install. Each item runs its own command (build, mcp add, toolchain add) with its checks, in the background or in a terminal tab; only signed entries are offered. What is installed stays when you cancel: Install… again does the rest.',
        'de': 'Kreuzen Sie an, was installiert werden soll. Jeder Eintrag führt seinen eigenen Befehl aus (build, mcp add, toolchain add) mit dessen Prüfungen, im Hintergrund oder in einem Terminal-Tab; angeboten werden nur signierte Einträge. Was installiert ist, bleibt beim Abbrechen: noch einmal Installieren… macht den Rest.'},
    'Tick everything signed that is not installed yet (as sandbox-ai install --all: not a pending MCP server, nor one that needs a secret, nor one under a license, only the newest toolchains)': {
        'en': 'Tick everything signed that is not installed yet (as sandbox-ai install --all: not a pending MCP server, nor one that needs a secret, nor one under a license, only the newest toolchains)',
        'de': 'Alles Signierte ankreuzen, das noch nicht installiert ist (wie sandbox-ai install --all: kein ausstehender MCP-Server, keiner, der ein Geheimnis braucht oder unter einer Lizenz steht, und nur die neuesten Toolchains)'},
    "The same in a terminal tab of the app: what asks a question (a pending MCP server's build, a license) is asked there": {
        'en': "The same in a terminal tab of the app: what asks a question (a pending MCP server's build, a license) is asked there",
        'de': 'Dasselbe in einem Terminal-Tab der App: was eine Rückfrage stellt (der Bau eines ausstehenden MCP-Servers, eine Lizenz), wird dort gefragt'},
    'Step {step} of {steps}: {name}': {
        'en': 'Step {step} of {steps}: {name}',
        'de': 'Schritt {step} von {steps}: {name}'},
    'Cancelled: {done} installed, {left} not started. What is installed stays; Install… again does the rest.': {
        'en': 'Cancelled: {done} installed, {left} not started. What is installed stays; Install… again does the rest.',
        'de': 'Abgebrochen: {done} installiert, {left} nicht gestartet. Was installiert ist, bleibt; noch einmal Installieren… macht den Rest.'},
    'Done: {done} installed, {skipped} skipped.': {
        'en': 'Done: {done} installed, {skipped} skipped.',
        'de': 'Fertig: {done} installiert, {skipped} übersprungen.'},
    '{done} installed, {failed} failed: {why}. Install… again does what is left.': {
        'en': '{done} installed, {failed} failed: {why}. Install… again does what is left.',
        'de': '{done} installiert, {failed} fehlgeschlagen: {why}. Noch einmal Installieren… macht, was übrig ist.'},
    'Not enough room in {place} ({path}): {free} free, about {need} needed. It goes on all the same; a step that runs out of room fails and is listed.': {
        'en': 'Not enough room in {place} ({path}): {free} free, about {need} needed. It goes on all the same; a step that runs out of room fails and is listed.',
        'de': 'Nicht genug Platz in {place} ({path}): {free} frei, etwa {need} nötig. Es läuft trotzdem weiter; ein Schritt, dem der Platz ausgeht, schlägt fehl und wird aufgelistet.'},
    'An installation is still running': {
        'en': 'An installation is still running',
        'de': 'Eine Installation läuft noch'},
    'The installation is still running. Cancel it and close? The step that runs is ended with what it started; what is installed stays, and Install… does the rest later.': {
        'en': 'The installation is still running. Cancel it and close? The step that runs is ended with what it started; what is installed stays, and Install… does the rest later.',
        'de': 'Die Installation läuft noch. Abbrechen und schließen? Der laufende Schritt wird mit dem, was er gestartet hat, beendet; was installiert ist, bleibt, und Installieren… macht den Rest später.'},
    'license: {name} ({url}); you accept it when you install it': {
        'en': 'license: {name} ({url}); you accept it when you install it',
        'de': 'Lizenz: {name} ({url}); Sie akzeptieren sie mit der Installation'},
    'an older line (All takes the newest)': {
        'en': 'an older line (All takes the newest)',
        'de': 'eine ältere Linie (Alle nimmt die neueste)'},
    'The free room in {place} is not known.': {
        'en': 'The free room in {place} is not known.',
        'de': 'Der freie Platz in {place} ist nicht bekannt.'},
    'Free in {place}: {free}': {
        'en': 'Free in {place}: {free}',
        'de': 'Frei in {place}: {free}'},
    '{count} chosen; installed in the background, with progress and Cancel': {
        'en': '{count} chosen; installed in the background, with progress and Cancel',
        'de': '{count} gewählt; wird im Hintergrund installiert, mit Fortschritt und Abbrechen'},
    '{count} chosen; installed in a terminal tab': {
        'en': '{count} chosen; installed in a terminal tab',
        'de': '{count} gewählt; wird in einem Terminal-Tab installiert'},
    'License': {
        'en': 'License',
        'de': 'Lizenz'},
    'These are under a license you have not accepted yet. Installing them says that you accept it - read it first (the address is given):\n\n{list}': {
        'en': 'These are under a license you have not accepted yet. Installing them says that you accept it - read it first (the address is given):\n\n{list}',
        'de': 'Diese stehen unter einer Lizenz, die Sie noch nicht akzeptiert haben. Mit der Installation akzeptieren Sie sie - lesen Sie sie vorher (die Adresse steht dabei):\n\n{list}'},
    'I accept': {
        'en': 'I accept',
        'de': 'Ich akzeptiere'},
    '&Install': {
        'en': '&Install',
        'de': '&Installieren'},
    'A checklist of what starts need: tick all, nothing or a part, then Install… (sandbox-ai install)': {
        'en': 'A checklist of what starts need: tick all, nothing or a part, then Install… (sandbox-ai install)',
        'de': 'Eine Checkliste dessen, was Starts brauchen: alles, nichts oder einen Teil ankreuzen, dann Installieren… (sandbox-ai install)'},
    'Agent images': {
        'en': 'Agent images',
        'de': 'Agent-Images'},
    'Agent images…': {
        'en': 'Agent images…',
        'de': 'Agent-Images…'},
    'All': {
        'en': 'All',
        'de': 'Alle'},
    'None': {
        'en': 'None',
        'de': 'Keine'},
    'Install on {host}': {
        'en': 'Install on {host}',
        'de': 'Installieren auf {host}'},
    'Install these on {host}, one after the other, in a terminal tab?\n\n{list}': {
        'en': 'Install these on {host}, one after the other, in a terminal tab?\n\n{list}',
        'de': 'Diese auf {host} installieren, eines nach dem anderen, in einem Terminal-Tab?\n\n{list}'},
    'Install {count}…': {
        'en': 'Install {count}…',
        'de': '{count} installieren…'},
    'MCP servers…': {
        'en': 'MCP servers…',
        'de': 'MCP-Server…'},
    'Note': {
        'en': 'Note',
        'de': 'Hinweis'},
    'Pending MCP servers ({list}) have no signed image yet: each is built there from its reviewed source, unsigned, only after its own question in the terminal.': {
        'en': 'Pending MCP servers ({list}) have no signed image yet: each is built there from its reviewed source, unsigned, only after its own question in the terminal.',
        'de': 'Ausstehende MCP-Server ({list}) haben noch kein signiertes Image: jeder wird dort aus seinem geprüften Quelltext gebaut, unsigniert, erst nach seiner eigenen Rückfrage im Terminal.'},
    'Read the list again': {
        'en': 'Read the list again',
        'de': 'Die Liste neu lesen'},
    'Reading what {host} has and what the catalogs offer…': {
        'en': 'Reading what {host} has and what the catalogs offer…',
        'de': 'Es wird gelesen, was {host} hat und was die Kataloge anbieten…'},
    'Tick something first': {
        'en': 'Tick something first',
        'de': 'Kreuzen Sie zuerst etwas an'},
    'Toolchains…': {
        'en': 'Toolchains…',
        'de': 'Toolchains…'},
    'What can be installed': {
        'en': 'What can be installed',
        'de': 'Was installiert werden kann'},
    'What presets need': {
        'en': 'What presets need',
        'de': 'Was Vorlagen brauchen'},
    'What presets need…': {
        'en': 'What presets need…',
        'de': 'Was Vorlagen brauchen…'},
    'Where to install: this machine, or a host of sandbox-ai hosts': {
        'en': 'Where to install: this machine, or a host of sandbox-ai hosts',
        'de': 'Wo installiert wird: dieser Rechner oder ein Host von sandbox-ai hosts'},
    'needs {list}': {
        'en': 'needs {list}',
        'de': 'braucht {list}'},
    'pending (built after a question)': {
        'en': 'pending (built after a question)',
        'de': 'ausstehend (nach Rückfrage gebaut)'},
    'sandbox-ai on {host} has no install command yet: update it (Hosts page)': {
        'en': 'sandbox-ai on {host} has no install command yet: update it (Hosts page)',
        'de': 'sandbox-ai auf {host} hat noch keinen Befehl install: aktualisieren Sie es (Seite Hosts)'},
    '{count} installed of {total}': {
        'en': '{count} installed of {total}',
        'de': '{count} von {total} installiert'},
    # == What a sandbox may reach, and why: its start's allowances with their source (2026-11-24) ==
    "the start's own options": {
        'en': "the start's own options",
        'de': 'die eigenen Optionen des Starts'},
    '--frontier': {
        'en': '--frontier',
        'de': '--frontier'},
    '--llm': {
        'en': '--llm',
        'de': '--llm'},
    'Allow always…': {
        'en': 'Allow always…',
        'de': 'Immer erlauben…'},
    'Holds for': {
        'en': 'Holds for',
        'de': 'Gilt für'},
    'What it may reach…': {
        'en': 'What it may reach…',
        'de': 'Was sie erreichen darf…'},
    'What the selected sandbox may reach and why: what its start opened, each with its source, and what was allowed during the run (sandbox-ai net show)': {
        'en': 'What the selected sandbox may reach and why: what its start opened, each with its source, and what was allowed during the run (sandbox-ai net show)',
        'de': 'Was die gewählte Sandbox erreichen darf und warum: was ihr Start geöffnet hat, jeweils mit seiner Quelle, und was während des Laufs erlaubt wurde (sandbox-ai net show)'},
    'a Git login': {
        'en': 'a Git login',
        'de': 'ein Git-Login'},
    'a publish login': {
        'en': 'a publish login',
        'de': 'ein Veröffentlichungs-Login'},
    "a toolchain's registries": {
        'en': "a toolchain's registries",
        'de': 'die Registrys einer Toolchain'},
    'allowed during this run': {
        'en': 'allowed during this run',
        'de': 'während dieses Laufs erlaubt'},
    'an API key': {
        'en': 'an API key',
        'de': 'ein API-Schlüssel'},
    'an agent feature': {
        'en': 'an agent feature',
        'de': 'eine Funktion des Agenten'},
    'approved always': {
        'en': 'approved always',
        'de': 'immer freigegeben'},
    'Host wildcards': {
        'en': 'Host wildcards',
        'de': 'Host-Wildcards'},
    'Addresses': {
        'en': 'Addresses',
        'de': 'Adressen'},
    'Networks': {
        'en': 'Networks',
        'de': 'Netze'},
    'Host ports': {
        'en': 'Host ports',
        'de': 'Host-Ports'},
    'Helpers': {
        'en': 'Helpers',
        'de': 'Helfer'},
    'Companions': {
        'en': 'Companions',
        'de': 'Begleiter'},
    'allowed by you': {
        'en': 'allowed by you',
        'de': 'von Ihnen erlaubt'},
    'allowed by --ask allow': {
        'en': 'allowed by --ask allow',
        'de': 'von --ask allow erlaubt'},
    'no record who opened it': {
        'en': 'no record who opened it',
        'de': 'nicht festgehalten, wer es öffnete'},
    'added by you': {
        'en': 'added by you',
        'de': 'von Ihnen hinzugefügt'},
    'set by you': {
        'en': 'set by you',
        'de': 'von Ihnen gesetzt'},
    'approved once': {
        'en': 'approved once',
        'de': 'einmal freigegeben'},
    'approved for the run': {
        'en': 'approved for the run',
        'de': 'für den Lauf freigegeben'},
    'real DNS': {
        'en': 'real DNS',
        'de': 'echtes DNS'},
    'Stop and save': {
        'en': 'Stop and save',
        'de': 'Stoppen und speichern'},
    'Stop without saving': {
        'en': 'Stop without saving',
        'de': 'Stoppen ohne Speichern'},
    'Nothing of {name} can be saved: {why}': {
        'en': 'Nothing of {name} can be saved: {why}',
        'de': 'Von {name} kann nichts gespeichert werden: {why}'},
    'Saved for later starts': {
        'en': 'Saved for later starts',
        'de': 'Für spätere Starts gespeichert'},
    '{name}: save into {path}?': {
        'en': '{name}: save into {path}?',
        'de': '{name}: in {path} speichern?'},
    'Save into {path}?': {
        'en': 'Save into {path}?',
        'de': 'In {path} speichern?'},
    'also kept in the session': {
        'en': 'also kept in the session',
        'de': 'auch in der Sitzung behalten'},
    'Never saved: {what} ({why})': {
        'en': 'Never saved: {what} ({why})',
        'de': 'Nie gespeichert: {what} ({why})'},
    'Ticked: what you gave for the run or longer. Not ticked: approved once, or not by you. What is saved, every later start of the project gets.': {
        'en': 'Ticked: what you gave for the run or longer. Not ticked: approved once, or not by you. What is saved, every later start of the project gets.',
        'de': 'Angehakt: was Sie für den Lauf oder länger gaben. Nicht angehakt: einmal freigegeben oder nicht von Ihnen. Was gespeichert wird, bekommt jeder spätere Start des Projekts.'},
    'ask, with the list': {
        'en': 'ask, with the list',
        'de': 'fragen, mit der Liste'},
    'save the ticked ones without asking': {
        'en': 'save the ticked ones without asking',
        'de': 'die angehakten ungefragt speichern'},
    'never save, never ask': {
        'en': 'never save, never ask',
        'de': 'nie speichern, nie fragen'},
    'When a sandbox ends': {
        'en': 'When a sandbox ends',
        'de': 'Wenn eine Sandbox endet'},
    'What a sandbox got while it ran (hosts allowed, folders, MCP servers ...) and its project file lacks: asked about at its Stop, or saved there unasked (keep_at_stop in {path}). Logins and secrets never.': {
        'en': 'What a sandbox got while it ran (hosts allowed, folders, MCP servers ...) and its project file lacks: asked about at its Stop, or saved there unasked (keep_at_stop in {path}). Logins and secrets never.',
        'de': 'Was eine Sandbox während ihres Laufs bekam (erlaubte Hosts, Ordner, MCP-Server ...) und ihrer Projektdatei fehlt: beim Stoppen gefragt oder dort ungefragt gespeichert (keep_at_stop in {path}). Logins und Geheimnisse nie.'},
    'Save what a run got into its project file at every stop, without asking? Every later start of that project gets it.': {
        'en': 'Save what a run got into its project file at every stop, without asking? Every later start of that project gets it.',
        'de': 'Was ein Lauf bekam, bei jedem Stoppen ungefragt in seine Projektdatei speichern? Jeder spätere Start dieses Projekts bekommt es.'},
    'Save without asking': {
        'en': 'Save without asking',
        'de': 'Ungefragt speichern'},
    'every destination (--egress-all-allow)': {
        'en': 'every destination (--egress-all-allow)',
        'de': 'jedes Ziel (--egress-all-allow)'},
    'every start of the project': {
        'en': 'every start of the project',
        'de': 'jeden Start des Projekts'},
    'no network (--offline)': {
        'en': 'no network (--offline)',
        'de': 'kein Netzwerk (--offline)'},
    "the administrator's policy": {
        'en': "the administrator's policy",
        'de': 'die Richtlinie des Administrators'},
    "the agent's provider": {
        'en': "the agent's provider",
        'de': 'der Anbieter des Agenten'},
    'the profile': {
        'en': 'the profile',
        'de': 'das Profil'},
    'the project file': {
        'en': 'the project file',
        'de': 'die Projektdatei'},
    'ended by a signal': {
        'en': 'ended by a signal',
        'de': 'durch ein Signal beendet'},
    'out of memory': {
        'en': 'out of memory',
        'de': 'Speicher erschöpft'},
    'ended by the memory guard': {
        'en': 'ended by the memory guard',
        'de': 'vom Speicherwächter beendet'},
    'its network helper ended': {
        'en': 'its network helper ended',
        'de': 'sein Netzwerkhelfer endete'},
    'its pod was removed': {
        'en': 'its pod was removed',
        'de': 'sein Pod wurde entfernt'},
    'your user session ended': {
        'en': 'your user session ended',
        'de': 'Ihre Benutzersitzung endete'},
    'the start failed': {
        'en': 'the start failed',
        'de': 'der Start ist fehlgeschlagen'},
    'ended, cause unknown': {
        'en': 'ended, cause unknown',
        'de': 'beendet, Ursache unbekannt'},
    'the machine shut down': {
        'en': 'the machine shut down',
        'de': 'der Rechner fuhr herunter'},
    'the agent ended by itself': {
        'en': 'the agent ended by itself',
        'de': 'der Agent endete von selbst'},
    '{name} ended: {why}': {
        'en': '{name} ended: {why}',
        'de': '{name} endete: {why}'},
    '{count} sandboxes ended at {time}': {
        'en': '{count} sandboxes ended at {time}',
        'de': '{count} Sandboxen endeten um {time}'},
    "A cause outside them, not each one's own: {names}. Why… says more.": {
        'en': "A cause outside them, not each one's own: {names}. Why… says more.",
        'de': 'Eine Ursache außerhalb von ihnen, nicht bei jeder einzelnen: {names}. Warum… sagt mehr.'},
    'On this machine and on {hosts}: a cause between them - the network, or the provider. Why… says more.': {
        'en': 'On this machine and on {hosts}: a cause between them - the network, or the provider. Why… says more.',
        'de': 'Auf diesem Rechner und auf {hosts}: eine Ursache dazwischen - das Netzwerk oder der Anbieter. Warum… sagt mehr.'},
    'On {hosts}: a cause between them - the network, or the provider. Why… says more.': {
        'en': 'On {hosts}: a cause between them - the network, or the provider. Why… says more.',
        'de': 'Auf {hosts}: eine Ursache dazwischen - das Netzwerk oder der Anbieter. Warum… sagt mehr.'},
    "{host}: this host's sandbox-ai cannot say it - update it (sandbox-ai hosts update {host}): {error}": {
        'en': "{host}: this host's sandbox-ai cannot say it - update it (sandbox-ai hosts update {host}): {error}",
        'de': '{host}: das sandbox-ai dieses Hosts kann es nicht sagen - aktualisieren Sie es (sandbox-ai hosts update {host}): {error}'},
    "This machine's sandbox-ai cannot say it - update it (sandbox-ai update): {error}": {
        'en': "This machine's sandbox-ai cannot say it - update it (sandbox-ai update): {error}",
        'de': 'Das sandbox-ai dieses Rechners kann es nicht sagen - aktualisieren Sie es (sandbox-ai update): {error}'},
    '{host} cannot be reached: {error}': {
        'en': '{host} cannot be reached: {error}',
        'de': '{host} ist nicht erreichbar: {error}'},
    '[sandbox-ai: it ended: {why} - {evidence}. More: right-click › Why…]': {
        'en': '[sandbox-ai: it ended: {why} - {evidence}. More: right-click › Why…]',
        'de': '[sandbox-ai: sie endete: {why} - {evidence}. Mehr: Rechtsklick › Warum…]'},
    'Why it ended: {why} - {evidence}. More: right-click › Why…': {
        'en': 'Why it ended: {why} - {evidence}. More: right-click › Why…',
        'de': 'Warum sie endete: {why} - {evidence}. Mehr: Rechtsklick › Warum…'},
    'Why {name} ended': {
        'en': 'Why {name} ended',
        'de': 'Warum {name} endete'},
    'Why the sandboxes ended': {
        'en': 'Why the sandboxes ended',
        'de': 'Warum die Sandboxen endeten'},
    'Why…': {
        'en': 'Why…',
        'de': 'Warum…'},
    'Why the selected start ended: by what, its last lines, what to do - asked on its host (sandbox-ai why)': {
        'en': 'Why the selected start ended: by what, its last lines, what to do - asked on its host (sandbox-ai why)',
        'de': 'Warum der gewählte Start endete: wodurch, seine letzten Zeilen, was zu tun ist - auf seinem Host gefragt (sandbox-ai why)'},
    'It runs: it has not ended.': {
        'en': 'It runs: it has not ended.',
        'de': 'Sie läuft: sie ist nicht beendet.'},
    'ended: {why}': {
        'en': 'ended: {why}',
        'de': 'beendet: {why}'},
    'Why it ended: by what, its last lines, what to do (sandbox-ai why)': {
        'en': 'Why it ended: by what, its last lines, what to do (sandbox-ai why)',
        'de': 'Warum sie endete: wodurch, ihre letzten Zeilen, was zu tun ist (sandbox-ai why)'},
    "Only an agent's start says why it ended.": {
        'en': "Only an agent's start says why it ended.",
        'de': 'Nur der Start eines Agenten sagt, warum er endete.'},
    '{state}: {why}': {
        'en': '{state}: {why}',
        'de': '{state}: {why}'},
    'Why it ended: {evidence}. More: Why…': {
        'en': 'Why it ended: {evidence}. More: Why…',
        'de': 'Warum sie endete: {evidence}. Mehr: Warum…'},
    '{name} (not resolved yet)': {
        'en': '{name} (not resolved yet)',
        'de': '{name} (noch nicht aufgelöst)'},
    '{name} (does not exist)': {
        'en': '{name} (does not exist)',
        'de': '{name} (existiert nicht)'},
    'this start': {
        'en': 'this start',
        'de': 'diesen Start'},
    'until it ends': {
        'en': 'until it ends',
        'de': 'bis sie endet'},
    '{count} at its start': {
        'en': '{count} at its start',
        'de': '{count} bei seinem Start'},
    # == Sessions: the right click grouped (2026-11-24) ==
    'Look inside': {
        'en': 'Look inside',
        'de': 'Einsehen'},
    'Copy, move, export': {
        'en': 'Copy, move, export',
        'de': 'Kopieren, verschieben, exportieren'},
    # == List fields with suggestions: a list to choose from (2026-11-23) ==
    'Choose from the list, or type: {example}': {
        'en': 'Choose from the list, or type: {example}',
        'de': 'Aus der Liste wählen oder eingeben: {example}'},
    'Choose from the list, or type…': {
        'en': 'Choose from the list, or type…',
        'de': 'Aus der Liste wählen oder eingeben…'},
    # == The guide's questions of the Toolchains part (2026-11-22) ==
    # == The Help redesign of 2026-11-22: readable help pages, reading fonts ==
    'How do I…': {
        'en': 'How do I…',
        'de': 'Wie mache ich…'},
    'More about this': {
        'en': 'More about this',
        'de': 'Mehr dazu'},
    'Related': {
        'en': 'Related',
        'de': 'Verwandt'},
    'Show me': {
        'en': 'Show me',
        'de': 'Zeigen'},
    'not on screen now': {
        'en': 'not on screen now',
        'de': 'gerade nicht zu sehen'},
    'Screenshot of the page with its controls numbered': {
        'en': 'Screenshot of the page with its controls numbered',
        'de': 'Bildschirmfoto der Seite mit nummerierten Bedienelementen'},
    'Copied: {text}': {
        'en': 'Copied: {text}',
        'de': 'Kopiert: {text}'},
    'Reading font': {
        'en': 'Reading font',
        'de': 'Schrift zum Lesen'},
    "The theme's font": {
        'en': "The theme's font",
        'de': 'Die Schrift des Farbschemas'},
    "The theme's font, or the interface font chosen below.": {
        'en': "The theme's font, or the interface font chosen below.",
        'de': 'Die Schrift des Farbschemas oder die unten gewählte Schrift der Oberfläche.'},
    'Atkinson Hyperlegible Next (easy to tell apart)': {
        'en': 'Atkinson Hyperlegible Next (easy to tell apart)',
        'de': 'Atkinson Hyperlegible Next (leicht zu unterscheiden)'},
    'Made by the Braille Institute for readers with low vision: letters that are easy to tell apart, such as I, l and 1 or O and 0.': {
        'en': 'Made by the Braille Institute for readers with low vision: letters that are easy to tell apart, such as I, l and 1 or O and 0.',
        'de': 'Vom Braille Institute für Menschen mit Sehschwäche gemacht: Buchstaben, die leicht zu unterscheiden sind, etwa I, l und 1 oder O und 0.'},
    'OpenDyslexic (for dyslexia)': {
        'en': 'OpenDyslexic (for dyslexia)',
        'de': 'OpenDyslexic (für Legasthenie)'},
    'Letters with heavy bottoms and distinct shapes, made for readers with dyslexia. Wider than most fonts.': {
        'en': 'Letters with heavy bottoms and distinct shapes, made for readers with dyslexia. Wider than most fonts.',
        'de': 'Buchstaben mit schwerem Fuß und deutlichen Formen, gemacht für Menschen mit Legasthenie. Breiter als die meisten Schriften.'},
    'Lexend (wide spacing, calm reading)': {
        'en': 'Lexend (wide spacing, calm reading)',
        'de': 'Lexend (weite Abstände, ruhiges Lesen)'},
    'Wide letters and spacing, made to make reading easier and faster, also with dyslexia.': {
        'en': 'Wide letters and spacing, made to make reading easier and faster, also with dyslexia.',
        'de': 'Breite Buchstaben und Abstände: Lesen wird leichter und schneller, auch bei Legasthenie.'},
    "{font} is missing from this copy of the app: the theme's font is used.": {
        'en': "{font} is missing from this copy of the app: the theme's font is used.",
        'de': '{font} fehlt in dieser Kopie der App: Die Schrift des Farbschemas wird verwendet.'},
    'The app downloads no fonts: the reading fonts come with it; an interface or monospace font marked not installed says how to get it (point at it in the list). Terminal tabs opened from now on use the monospace font.': {
        'en': 'The app downloads no fonts: the reading fonts come with it; an interface or monospace font marked not installed says how to get it (point at it in the list). Terminal tabs opened from now on use the monospace font.',
        'de': 'Die App lädt keine Schriften herunter: Die Schriften zum Lesen kommen mit ihr; eine als nicht installiert markierte Schrift der Oberfläche oder Festbreitenschrift sagt, wie man sie bekommt (zeigen Sie in der Liste darauf). Ab jetzt geöffnete Terminal-Tabs verwenden die Festbreitenschrift.'},
    'Fonts that come with the app: {fonts} (SIL Open Font License 1.1; the licences are in {folder})': {
        'en': 'Fonts that come with the app: {fonts} (SIL Open Font License 1.1; the licences are in {folder})',
        'de': 'Schriften, die mit der App kommen: {fonts} (SIL Open Font License 1.1; die Lizenzen liegen in {folder})'},
    # == The Start page: Board and Expert are two views of one start (2026-11-22) ==
    "sandbox-ai AGENT [options] [-- the agent's arguments]": {
        'en': "sandbox-ai AGENT [options] [-- the agent's arguments]",
        'de': 'sandbox-ai AGENT [Optionen] [-- Argumente des Agenten]'},
    'Name the agent first: {form} (agents: {agents})': {
        'en': 'Name the agent first: {form} (agents: {agents})',
        'de': 'Nennen Sie zuerst den Agenten: {form} (Agenten: {agents})'},
    '{word} is not an agent of sandbox-ai: the line of a start is {form} (agents: {agents})': {
        'en': '{word} is not an agent of sandbox-ai: the line of a start is {form} (agents: {agents})',
        'de': '{word} ist kein Agent von sandbox-ai: Die Zeile eines Starts lautet {form} (Agenten: {agents})'},
    "{word} belongs to no option (the agent's own arguments come after --)": {
        'en': "{word} belongs to no option (the agent's own arguments come after --)",
        'de': '{word} gehört zu keiner Option (die eigenen Argumente des Agenten stehen nach --)'},
    'The command line cannot be read: {why}': {
        'en': 'The command line cannot be read: {why}',
        'de': 'Die Befehlszeile lässt sich nicht lesen: {why}'},
    'hosts run needs the name of the host it starts on: sandbox-ai hosts run HOST -- AGENT [options]': {
        'en': 'hosts run needs the name of the host it starts on: sandbox-ai hosts run HOST -- AGENT [options]',
        'de': 'hosts run braucht den Namen des Hosts, auf dem gestartet wird: sandbox-ai hosts run HOST -- AGENT [Optionen]'},
    '{option} needs a value': {
        'en': '{option} needs a value',
        'de': '{option} braucht einen Wert'},
    'sandbox-ai has no option {option}': {
        'en': 'sandbox-ai has no option {option}',
        'de': 'sandbox-ai hat keine Option {option}'},
    "The options of the start no other part shows (the security mode, canaries, a name, checkpoints, sandbox-ai's own presets ...), exactly as on the command line; the Expert view has a field for each": {
        'en': "The options of the start no other part shows (the security mode, canaries, a name, checkpoints, sandbox-ai's own presets ...), exactly as on the command line; the Expert view has a field for each",
        'de': 'Die Optionen des Starts, die kein anderer Baustein zeigt (der Sicherheitsmodus, Canaries, ein Name, Checkpoints, die eigenen Vorlagen von sandbox-ai ...), genau wie auf der Befehlszeile; die Ansicht Experte hat für jede ein Feld'},
    'a quotation mark is not closed': {
        'en': 'a quotation mark is not closed',
        'de': 'ein Anführungszeichen ist nicht geschlossen'},
    'a backslash at the end escapes nothing': {
        'en': 'a backslash at the end escapes nothing',
        'de': 'ein Backslash am Ende maskiert nichts'},
    'Copy command': {
        'en': 'Copy command',
        'de': 'Befehl kopieren'},
    "Copy the command line of this board's start (to run it in a terminal); the Expert view shows it and takes a line typed or pasted": {
        'en': "Copy the command line of this board's start (to run it in a terminal); the Expert view shows it and takes a line typed or pasted",
        'de': 'Die Befehlszeile des Starts dieses Boards kopieren (um sie in einem Terminal auszuführen); die Ansicht Experte zeigt sie und nimmt eine getippte oder eingefügte Zeile an'},
    'Copied: {command}': {
        'en': 'Copied: {command}',
        'de': 'Kopiert: {command}'},
    'Change the start': {
        'en': 'Change the start',
        'de': 'Start ändern'},
    'e.g. --mode high --name night': {
        'en': 'e.g. --mode high --name night',
        'de': 'z. B. --mode high --name night'},
    'Why the options are not taken': {
        'en': 'Why the options are not taken',
        'de': 'Warum die Optionen nicht übernommen werden'},
    "-- ends the options: the agent's own arguments belong to the part Agent": {
        'en': "-- ends the options: the agent's own arguments belong to the part Agent",
        'de': '-- beendet die Optionen: Die eigenen Argumente des Agenten gehören zum Baustein Agent'},
    'Options of the start that no other part shows, as on the command line. An option another part owns moves to that part.': {
        'en': 'Options of the start that no other part shows, as on the command line. An option another part owns moves to that part.',
        'de': 'Optionen des Starts, die kein anderer Baustein zeigt, wie auf der Befehlszeile. Eine Option, die einem anderen Baustein gehört, wandert zu diesem Baustein.'},
    'The Expert view of this page has a field for every option, and the whole command line.': {
        'en': 'The Expert view of this page has a field for every option, and the whole command line.',
        'de': 'Die Ansicht Experte dieser Seite hat für jede Option ein Feld und die ganze Befehlszeile.'},
    'The options cannot be read: a quotation mark is not closed': {
        'en': 'The options cannot be read: a quotation mark is not closed',
        'de': 'Die Optionen lassen sich nicht lesen: Ein Anführungszeichen ist nicht geschlossen'},
    'Start an agent in a sandbox. The page shows one start in two views, with a switch above it: Board (the start as parts and connections; the page opens with it) and Expert, shown here - the project folder, the agent, every option a field and the whole command line as text to edit or paste. Both are always the same start: what you change in one is in the other at once, Undo covers both, and Start runs the same command from either.': {
        'en': 'Start an agent in a sandbox. The page shows one start in two views, with a switch above it: Board (the start as parts and connections; the page opens with it) and Expert, shown here - the project folder, the agent, every option a field and the whole command line as text to edit or paste. Both are always the same start: what you change in one is in the other at once, Undo covers both, and Start runs the same command from either.',
        'de': 'Einen Agenten in einer Sandbox starten. Die Seite zeigt einen Start in zwei Ansichten, mit einem Schalter darüber: Board (der Start als Bausteine und Verbindungen; damit öffnet sich die Seite) und Experte, hier gezeigt - der Projektordner, der Agent, jede Option ein Feld und die ganze Befehlszeile als Text zum Bearbeiten oder Einfügen. Beide sind immer derselbe Start: Was Sie in der einen ändern, steht sofort in der anderen, Rückgängig gilt für beide, und Start führt aus beiden denselben Befehl aus.'},
    "Type --offline into the command line, then press Dry run to see the launcher's verdict without starting.": {
        'en': "Type --offline into the command line, then press Dry run to see the launcher's verdict without starting.",
        'de': 'Tippen Sie --offline in die Befehlszeile und drücken Sie dann Probelauf, um das Urteil des Launchers zu sehen, ohne zu starten.'},
    'Board: Board view': {
        'en': 'Board: Board view',
        'de': 'Board: Ansicht Board'},
    'Board: Expert view': {
        'en': 'Board: Expert view',
        'de': 'Board: Ansicht Experte'},
    'The Board view: the same start as nodes - the agent, its folders, the proxy, the network and everything else; options no part shows are on the part Other options. The checks below follow every change; Apply writes .sandbox-ai.json after showing it. The Expert view shows this very start as fields and its command line.': {
        'en': 'The Board view: the same start as nodes - the agent, its folders, the proxy, the network and everything else; options no part shows are on the part Other options. The checks below follow every change; Apply writes .sandbox-ai.json after showing it. The Expert view shows this very start as fields and its command line.',
        'de': 'Die Ansicht Board: derselbe Start als Knoten - der Agent, seine Ordner, der Proxy, das Netzwerk und alles andere; Optionen, die kein Baustein zeigt, stehen auf dem Baustein Weitere Optionen. Die Prüfungen darunter folgen jeder Änderung; Übernehmen schreibt .sandbox-ai.json, nachdem es sie gezeigt hat. Die Ansicht Experte zeigt genau diesen Start als Felder und seine Befehlszeile.'},
    'Double-click a part in the list on the left to add it: the guide helps you set it up. Then choose Expert above the page (or F6) and find it in the command line.': {
        'en': 'Double-click a part in the list on the left to add it: the guide helps you set it up. Then choose Expert above the page (or F6) and find it in the command line.',
        'de': 'Doppelklicken Sie links in der Liste auf einen Baustein, um ihn hinzuzufügen: Der Guide hilft beim Einrichten. Wählen Sie dann Experte über der Seite (oder F6) und finden Sie ihn in der Befehlszeile.'},
    'The start as parts and connections: drag parts onto the board, connect them, set them in their properties': {
        'en': 'The start as parts and connections: drag parts onto the board, connect them, set them in their properties',
        'de': 'Der Start als Bausteine und Verbindungen: Bausteine auf das Board ziehen, verbinden und in ihren Eigenschaften einstellen'},
    'Expert': {
        'en': 'Expert',
        'de': 'Experte'},
    'The same start as text: every option a field, and the whole command line to read, edit or paste': {
        'en': 'The same start as text: every option a field, and the whole command line to read, edit or paste',
        'de': 'Derselbe Start als Text: jede Option ein Feld und die ganze Befehlszeile zum Lesen, Bearbeiten oder Einfügen'},
    'View of the Board page': {
        'en': 'View of the Board page',
        'de': 'Ansicht der Seite Board'},
    "The agent's arguments cannot be read: a quotation mark is not closed": {
        'en': "The agent's arguments cannot be read: a quotation mark is not closed",
        'de': 'Die Argumente des Agenten lassen sich nicht lesen: Ein Anführungszeichen ist nicht geschlossen'},
    '{view} view': {
        'en': '{view} view',
        'de': 'Ansicht {view}'},
    ' (and {count} more: the Board view lists them)': {
        'en': ' (and {count} more: the Board view lists them)',
        'de': ' (und {count} weitere: Die Ansicht Board listet sie auf)'},
    '{view}: {what} ({keys} switches the view)': {
        'en': '{view}: {what} ({keys} switches the view)',
        'de': '{view}: {what} ({keys} wechselt die Ansicht)'},
    '{host} is not a host of sandbox-ai hosts': {
        'en': '{host} is not a host of sandbox-ai hosts',
        'de': '{host} ist kein Host von sandbox-ai hosts'},
    'Copy the command line of this start (to run it in a terminal)': {
        'en': 'Copy the command line of this start (to run it in a terminal)',
        'de': 'Die Befehlszeile dieses Starts kopieren (um sie in einem Terminal auszuführen)'},
    'What is wrong with the command line or the start': {
        'en': 'What is wrong with the command line or the start',
        'de': 'Was an der Befehlszeile oder am Start nicht stimmt'},
    'Show on the Board': {
        'en': 'Show on the Board',
        'de': 'Auf dem Board zeigen'},
    'Switch to the Board view of this start: its parts, every finding, and what a start that waits is preparing': {
        'en': 'Switch to the Board view of this start: its parts, every finding, and what a start that waits is preparing',
        'de': 'Zur Ansicht Board dieses Starts wechseln: seine Teile, jeder Befund und was ein wartender Start gerade vorbereitet'},
    'Undo the last change of this start, wherever it was made (Board or Expert)': {
        'en': 'Undo the last change of this start, wherever it was made (Board or Expert)',
        'de': 'Die letzte Änderung dieses Starts rückgängig machen, wo immer sie gemacht wurde (Board oder Experte)'},
    'Redo the change undone last': {
        'en': 'Redo the change undone last',
        'de': 'Die zuletzt rückgängig gemachte Änderung wiederholen'},
    "Write .sandbox-ai.json into the first workspace and trust it, after showing it and what changes (the Board's Apply)": {
        'en': "Write .sandbox-ai.json into the first workspace and trust it, after showing it and what changes (the Board's Apply)",
        'de': '.sandbox-ai.json in den ersten Arbeitsordner schreiben und ihr vertrauen, nachdem sie und die Änderungen gezeigt wurden (das Übernehmen des Boards)'},
    "Show the project's .sandbox-ai.json as this start has it and what changes, then write and trust exactly that (the Board's Apply)": {
        'en': "Show the project's .sandbox-ai.json as this start has it and what changes, then write and trust exactly that (the Board's Apply)",
        'de': 'Die .sandbox-ai.json des Projekts zeigen, wie dieser Start sie hat, und was sich ändert, dann genau sie schreiben und ihr vertrauen (das Übernehmen des Boards)'},
    'On the Board page…': {
        'en': 'On the Board page…',
        'de': 'Auf der Seite Board…'},
    "Show this session's whole start on the Board page, with what is added here: as a board or as fields and its command line, to look at, change and start as a new start. The session itself is not changed (only OK does that); Take out is not applied there.": {
        'en': "Show this session's whole start on the Board page, with what is added here: as a board or as fields and its command line, to look at, change and start as a new start. The session itself is not changed (only OK does that); Take out is not applied there.",
        'de': 'Den ganzen Start dieser Sitzung auf der Seite Board zeigen, mit dem, was hier hinzugefügt ist: als Board oder als Felder und Befehlszeile, zum Ansehen, Ändern und Starten als neuer Start. Die Sitzung selbst wird nicht geändert (das tut nur OK); Herausnehmen gilt dort nicht.'},
    "The start as its command line: sandbox-ai AGENT [options] [-- the agent's arguments]. Edit or paste a line here: once it can be read, the fields above (and the Board) show it; a line that cannot be read changes nothing and says why below.": {
        'en': "The start as its command line: sandbox-ai AGENT [options] [-- the agent's arguments]. Edit or paste a line here: once it can be read, the fields above (and the Board) show it; a line that cannot be read changes nothing and says why below.",
        'de': 'Der Start als seine Befehlszeile: sandbox-ai AGENT [Optionen] [-- Argumente des Agenten]. Bearbeiten Sie hier eine Zeile oder fügen Sie eine ein: Sobald sie lesbar ist, zeigen die Felder darüber (und das Board) sie; eine Zeile, die sich nicht lesen lässt, ändert nichts und sagt darunter, warum.'},
    'Board: switch between the Board and Expert views': {
        'en': 'Board: switch between the Board and Expert views',
        'de': 'Board: zwischen den Ansichten Board und Experte umschalten'},
    'The other view of the Board page: Board (parts and connections) or Expert (fields and the command line); both show one start': {
        'en': 'The other view of the Board page: Board (parts and connections) or Expert (fields and the command line); both show one start',
        'de': 'Die andere Ansicht der Seite Board: Board (Bausteine und Verbindungen) oder Experte (Felder und die Befehlszeile); beide zeigen einen Start'},
    'The start does not go on yet: what it needs is checked, prepared or missing. The Board shows it, with what helps.': {
        'en': 'The start does not go on yet: what it needs is checked, prepared or missing. The Board shows it, with what helps.',
        'de': 'Der Start geht noch nicht weiter: Was er braucht, wird geprüft, vorbereitet oder fehlt. Das Board zeigt es, mit dem, was hilft.'},
    "With its Team part, Start starts a team: this line is each member's sandbox.": {
        'en': "With its Team part, Start starts a team: this line is each member's sandbox.",
        'de': 'Mit seinem Baustein Team startet Start ein Team: Diese Zeile ist die Sandbox jedes Mitglieds.'},
    'Options of the start that no other part shows, one per line as on the command line: the security mode (--mode high), a name (--name night), canaries, checkpoints. The Expert view has a field for each.': {
        'en': 'Options of the start that no other part shows, one per line as on the command line: the security mode (--mode high), a name (--name night), canaries, checkpoints. The Expert view has a field for each.',
        'de': 'Optionen des Starts, die kein anderer Baustein zeigt, eine pro Zeile wie auf der Befehlszeile: der Sicherheitsmodus (--mode high), ein Name (--name night), Canaries, Checkpoints. Die Ansicht Experte hat für jede ein Feld.'},
    # == LLM servers for all hosts (sandbox-ai llm share; 2026-11-22) ==
    'Its key is not kept on this host: keep it as the secret {name} here (Secrets), or tick this host for the key on {host}.': {
        'en': 'Its key is not kept on this host: keep it as the secret {name} here (Secrets), or tick this host for the key on {host}.',
        'de': 'Sein Schlüssel ist auf diesem Host nicht gespeichert: Speichern Sie ihn hier als Geheimnis {name} (Geheimnisse), oder haken Sie diesen Host auf {host} für den Schlüssel an.'},
    "Its key: this host's secret store is locked.": {
        'en': "Its key: this host's secret store is locked.",
        'de': 'Sein Schlüssel: Der Geheimnisspeicher dieses Hosts ist gesperrt.'},
    'Copy the entry to every host of sandbox-ai hosts and keep it in sync (sandbox-ai llm share) once it is saved; which hosts get its key: For all hosts… in the list': {
        'en': 'Copy the entry to every host of sandbox-ai hosts and keep it in sync (sandbox-ai llm share) once it is saved; which hosts get its key: For all hosts… in the list',
        'de': 'Den Eintrag auf jeden Host von sandbox-ai hosts kopieren und synchron halten (sandbox-ai llm share), sobald er gespeichert ist; welche Hosts seinen Schlüssel bekommen: Für alle Hosts… in der Liste'},
    'yes: {synced} of {count} hosts ready': {
        'en': 'yes: {synced} of {count} hosts ready',
        'de': 'ja: {synced} von {count} Hosts bereit'},
    'from {host}': {
        'en': 'from {host}',
        'de': 'von {host}'},
    'yes (no host yet)': {
        'en': 'yes (no host yet)',
        'de': 'ja (noch kein Host)'},
    'Managed from {host} (shared from there): a change here is replaced by its next change there; to keep one of your own, add it under another name.': {
        'en': 'Managed from {host} (shared from there): a change here is replaced by its next change there; to keep one of your own, add it under another name.',
        'de': 'Verwaltet von {host} (von dort geteilt): Eine Änderung hier wird bei der nächsten Änderung dort ersetzt; um einen eigenen zu behalten, legen Sie ihn unter einem anderen Namen an.'},
    'Not shared: only this host has it. For all hosts… copies it to every host of sandbox-ai hosts.': {
        'en': 'Not shared: only this host has it. For all hosts… copies it to every host of sandbox-ai hosts.',
        'de': 'Nicht geteilt: nur dieser Host hat ihn. Für alle Hosts… kopiert ihn auf jeden Host von sandbox-ai hosts.'},
    'not copied yet: {error}': {
        'en': 'not copied yet: {error}',
        'de': 'noch nicht kopiert: {error}'},
    'not copied yet': {
        'en': 'not copied yet',
        'de': 'noch nicht kopiert'},
    'copied, in sync': {
        'en': 'copied, in sync',
        'de': 'kopiert, synchron'},
    'key not asked yet': {
        'en': 'key not asked yet',
        'de': 'Schlüssel noch nicht abgefragt'},
    'reachable from there': {
        'en': 'reachable from there',
        'de': 'von dort erreichbar'},
    "Refused: a host's name that cannot be passed on.": {
        'en': "Refused: a host's name that cannot be passed on.",
        'de': 'Abgelehnt: ein Hostname, der nicht weitergegeben werden kann.'},
    'For all hosts: {name} on {host}': {
        'en': 'For all hosts: {name} on {host}',
        'de': 'Für alle Hosts: {name} auf {host}'},
    'For all hosts': {
        'en': 'For all hosts',
        'de': 'Für alle Hosts'},
    'Copy the entry to every host of sandbox-ai hosts, a host added later too (sandbox-ai llm share); off: llm unshare takes the copies and the keys sent away again': {
        'en': 'Copy the entry to every host of sandbox-ai hosts, a host added later too (sandbox-ai llm share); off: llm unshare takes the copies and the keys sent away again',
        'de': 'Den Eintrag auf jeden Host von sandbox-ai hosts kopieren, auch einen später hinzugefügten (sandbox-ai llm share); aus: llm unshare entfernt die Kopien und die geschickten Schlüssel wieder'},
    'copied, not in sync: {error}': {
        'en': 'copied, not in sync: {error}',
        'de': 'kopiert, nicht synchron: {error}'},
    'copied, not in sync': {
        'en': 'copied, not in sync',
        'de': 'kopiert, nicht synchron'},
    'Key sent to: {hosts}': {
        'en': 'Key sent to: {hosts}',
        'de': 'Schlüssel geschickt an: {hosts}'},
    "For all hosts copies this server's entry to every host of sandbox-ai hosts and keeps it in sync: a session there reaches the server directly, and each host checks that it can. Nothing secret is copied; its key goes only to the hosts ticked, into their own secret stores.": {
        'en': "For all hosts copies this server's entry to every host of sandbox-ai hosts and keeps it in sync: a session there reaches the server directly, and each host checks that it can. Nothing secret is copied; its key goes only to the hosts ticked, into their own secret stores.",
        'de': 'Für alle Hosts kopiert den Eintrag dieses Servers auf jeden Host von sandbox-ai hosts und hält ihn synchron: eine Sitzung dort erreicht den Server direkt, und jeder Host prüft, ob er das kann. Nichts Geheimes wird kopiert; sein Schlüssel geht nur an die angehakten Hosts, in deren eigene Geheimnisspeicher.'},
    'its key': {
        'en': 'its key',
        'de': 'sein Schlüssel'},
    'Send the key to {host}': {
        'en': 'Send the key to {host}',
        'de': 'Den Schlüssel an {host} schicken'},
    'State on {host}': {
        'en': 'State on {host}',
        'de': 'Zustand auf {host}'},
    'no key needed': {
        'en': 'no key needed',
        'de': 'kein Schlüssel nötig'},
    'key {names} sent': {
        'en': 'key {names} sent',
        'de': 'Schlüssel {names} geschickt'},
    'key {names} there (its own)': {
        'en': 'key {names} there (its own)',
        'de': 'Schlüssel {names} vorhanden (sein eigener)'},
    'key missing there': {
        'en': 'key missing there',
        'de': 'Schlüssel fehlt dort'},
    'its secret store is locked': {
        'en': 'its secret store is locked',
        'de': 'sein Geheimnisspeicher ist gesperrt'},
    'NOT reachable from there: {error}': {
        'en': 'NOT reachable from there: {error}',
        'de': 'von dort NICHT erreichbar: {error}'},
    'NOT reachable from there': {
        'en': 'NOT reachable from there',
        'de': 'von dort NICHT erreichbar'},
    'The key ({names}) kept in the secret store of {host} as well (over SSH, never on a command line); a host that keeps a secret of that name already uses its own': {
        'en': 'The key ({names}) kept in the secret store of {host} as well (over SSH, never on a command line); a host that keeps a secret of that name already uses its own',
        'de': 'Der Schlüssel ({names}) wird auch im Geheimnisspeicher von {host} gespeichert (über SSH, nie in einer Befehlszeile); ein Host, der schon ein Geheimnis dieses Namens hat, nutzt sein eigenes'},
    'This server needs no key.': {
        'en': 'This server needs no key.',
        'de': 'Dieser Server braucht keinen Schlüssel.'},
    'gets the copy when it is shared': {
        'en': 'gets the copy when it is shared',
        'de': 'bekommt die Kopie, sobald er geteilt wird'},
    'no host': {
        'en': 'no host',
        'de': 'kein Host'},
    'For all hosts…': {
        'en': 'For all hosts…',
        'de': 'Für alle Hosts…'},
    "Make the server reachable for every host of sandbox-ai hosts (sandbox-ai llm share): its entry copied there and kept in sync, its key only to the hosts ticked; each host's state": {
        'en': "Make the server reachable for every host of sandbox-ai hosts (sandbox-ai llm share): its entry copied there and kept in sync, its key only to the hosts ticked; each host's state",
        'de': 'Den Server für jeden Host von sandbox-ai hosts erreichbar machen (sandbox-ai llm share): sein Eintrag dorthin kopiert und synchron gehalten, sein Schlüssel nur an die angehakten Hosts; der Zustand jedes Hosts'},
    '{name} is managed from {origin} (shared from there): share it there.': {
        'en': '{name} is managed from {origin} (shared from there): share it there.',
        'de': '{name} wird von {origin} verwaltet (von dort geteilt): teilen Sie ihn dort.'},
    'Sharing {name} with the hosts…': {
        'en': 'Sharing {name} with the hosts…',
        'de': '{name} wird mit den Hosts geteilt…'},
    'Taking {name} away from the hosts…': {
        'en': 'Taking {name} away from the hosts…',
        'de': '{name} wird von den Hosts entfernt…'},
    'Could not share {name}: {error}': {
        'en': 'Could not share {name}: {error}',
        'de': '{name} konnte nicht geteilt werden: {error}'},
    '{name}: done.': {
        'en': '{name}: done.',
        'de': '{name}: erledigt.'},
    'Unshare': {
        'en': 'Unshare',
        'de': 'Nicht mehr teilen'},
    'Take {name} away from every host it is shared with? Its copies there are removed, with the keys sent; sessions there cannot start with it any more.': {
        'en': 'Take {name} away from every host it is shared with? Its copies there are removed, with the keys sent; sessions there cannot start with it any more.',
        'de': '{name} von jedem Host entfernen, mit dem er geteilt ist? Seine Kopien dort werden entfernt, mit den geschickten Schlüsseln; Sitzungen dort können nicht mehr mit ihm starten.'},
    'Send the key': {
        'en': 'Send the key',
        'de': 'Schlüssel schicken'},
    'Send the key of {name} ({names}) to {hosts}? It is kept in their secret stores from then on: whoever controls those hosts can use it.': {
        'en': 'Send the key of {name} ({names}) to {hosts}? It is kept in their secret stores from then on: whoever controls those hosts can use it.',
        'de': 'Den Schlüssel von {name} ({names}) an {hosts} schicken? Er wird von da an in deren Geheimnisspeichern gespeichert: wer diese Hosts kontrolliert, kann ihn nutzen.'},
    # == The bridge check of 2026-11-22: every click on New bridge… shows something ==
    'The sessions that run are being read: New bridge… opens once they are.': {
        'en': 'The sessions that run are being read: New bridge… opens once they are.',
        'de': 'Die laufenden Sitzungen werden gelesen: Neue Brücke… öffnet sich, sobald sie gelesen sind.'},
    'Checking the bridge {a} → {b} (sandbox-ai bridge add --dry-run)…': {
        'en': 'Checking the bridge {a} → {b} (sandbox-ai bridge add --dry-run)…',
        'de': 'Die Brücke {a} → {b} wird geprüft (sandbox-ai bridge add --dry-run)…'},
    'Making the bridge {a} → {b} (sandbox-ai bridge add)…': {
        'en': 'Making the bridge {a} → {b} (sandbox-ai bridge add)…',
        'de': 'Die Brücke {a} → {b} wird gebaut (sandbox-ai bridge add)…'},
    'This did not work: {error}': {
        'en': 'This did not work: {error}',
        'de': 'Das hat nicht funktioniert: {error}'},
    'What the bridges do now': {
        'en': 'What the bridges do now',
        'de': 'Was die Brücken gerade tun'},
    # == The app's audit before the 2026-11-21 release ==
    'Select a schedule first.': {
        'en': 'Select a schedule first.',
        'de': 'Wählen Sie zuerst einen Zeitplan.'},
    'It runs now.': {
        'en': 'It runs now.',
        'de': 'Er läuft gerade.'},
    'It is paused already.': {
        'en': 'It is paused already.',
        'de': 'Er ist schon pausiert.'},
    'It is not paused.': {
        'en': 'It is not paused.',
        'de': 'Er ist nicht pausiert.'},
    'Choose or type a folder or file first (Folder…, File… or Other machine…).': {
        'en': 'Choose or type a folder or file first (Folder…, File… or Other machine…).',
        'de': 'Wählen Sie zuerst einen Ordner oder eine Datei, oder geben Sie den Pfad ein (Ordner…, Datei… oder '
              'Anderer Rechner…).'},
    'Choose a device in the list or type its path first (a path under /dev/, or usb:VENDOR:PRODUCT[:SERIAL]).': {
        'en': 'Choose a device in the list or type its path first (a path under /dev/, or usb:VENDOR:PRODUCT[:SERIAL]).',
        'de': 'Wählen Sie zuerst ein Gerät in der Liste oder geben Sie seinen Pfad ein (ein Pfad unter /dev/ oder '
              'usb:HERSTELLER:PRODUKT[:SERIENNUMMER]).'},
    'Type the plugin first: NAME@MARKETPLACE, or for OpenCode an npm package name.': {
        'en': 'Type the plugin first: NAME@MARKETPLACE, or for OpenCode an npm package name.',
        'de': 'Geben Sie zuerst das Plugin ein: NAME@MARKTPLATZ, für OpenCode einen npm-Paketnamen.'},
    "Type the marketplace's source first: OWNER/REPO on GitHub, or https://… of a Git server.": {
        'en': "Type the marketplace's source first: OWNER/REPO on GitHub, or https://… of a Git server.",
        'de': 'Geben Sie zuerst die Quelle des Marktplatzes ein: OWNER/REPO auf GitHub oder https://… eines '
              'Git-Servers.'},
    'Tick at least one agent.': {
        'en': 'Tick at least one agent.',
        'de': 'Haken Sie mindestens einen Agenten an.'},
    "Choose the hook's file first.": {
        'en': "Choose the hook's file first.",
        'de': 'Wählen Sie zuerst die Datei des Hooks.'},
    "A Git login needs both: the server's URL and the variable, secret or file of its token.": {
        'en': "A Git login needs both: the server's URL and the variable, secret or file of its token.",
        'de': 'Ein Git-Login braucht beides: die URL des Servers und die Variable, das Geheimnis oder die Datei '
              'seines Tokens.'},
    'Type or tick what to allow first.': {
        'en': 'Type or tick what to allow first.',
        'de': 'Geben Sie zuerst ein oder haken Sie an, was erlaubt werden soll.'},
    'Type or tick what to take back first.': {
        'en': 'Type or tick what to take back first.',
        'de': 'Geben Sie zuerst ein oder haken Sie an, was zurückgenommen werden soll.'},
    "Select a variant first: an agent's own image is not deleted here.": {
        'en': "Select a variant first: an agent's own image is not deleted here.",
        'de': 'Wählen Sie zuerst eine Variante: Das eigene Image eines Agenten wird hier nicht gelöscht.'},
    'Type a name first.': {
        'en': 'Type a name first.',
        'de': 'Geben Sie zuerst einen Namen ein.'},
    'Choose an identity in the list first.': {
        'en': 'Choose an identity in the list first.',
        'de': 'Wählen Sie zuerst eine Identität in der Liste.'},
    # == Board review 2 (docs/reviews/board-review-2.md): a paste left out, a host that does not answer ==
    'The LLM servers of {host} could not be read: {error}': {
        'en': 'The LLM servers of {host} could not be read: {error}',
        'de': 'Die LLM-Server von {host} konnten nicht gelesen werden: {error}'},
    'The LLM servers of this computer could not be read: {error}': {
        'en': 'The LLM servers of this computer could not be read: {error}',
        'de': 'Die LLM-Server dieses Rechners konnten nicht gelesen werden: {error}'},
    'Show the board without a project folder': {
        'en': 'Show the board without a project folder',
        'de': 'Das Board ohne Projektordner zeigen'},
    'Connect with': {
        'en': 'Connect with',
        'de': 'Verbinden mit'},
    'Disconnect from': {
        'en': 'Disconnect from',
        'de': 'Trennen von'},
    'Disconnect': {
        'en': 'Disconnect',
        'de': 'Trennen'},
    'Not pasted: {count} of the parts on the clipboard cannot be read as parts of this app (their settings are not what a part keeps). The log names them.': {
        'en': 'Not pasted: {count} of the parts on the clipboard cannot be read as parts of this app (their settings are not what a part keeps). The log names them.',
        'de': 'Nicht eingefügt: {count} der Teile in der Zwischenablage lassen sich nicht als Teile dieser App lesen (ihre Einstellungen sind nicht, was ein Teil dort ablegt). Das Protokoll nennt sie.'},
    'These properties cannot be shown: the part holds settings this app does not keep there ({error}). Remove the part (Undo brings it back) and add it anew; the log window has the details.': {
        'en': 'These properties cannot be shown: the part holds settings this app does not keep there ({error}). Remove the part (Undo brings it back) and add it anew; the log window has the details.',
        'de': 'Diese Eigenschaften lassen sich nicht anzeigen: Das Teil enthält Einstellungen, die diese App dort nicht ablegt ({error}). Entfernen Sie das Teil (Rückgängig holt es zurück) und fügen Sie es neu hinzu; das Protokollfenster hat die Einzelheiten.'},
    '{host} does not answer: {message}': {
        'en': '{host} does not answer: {message}',
        'de': '{host} antwortet nicht: {message}'},
    '{host} does not answer': {
        'en': '{host} does not answer',
        'de': '{host} antwortet nicht'},
    # == the Approvals page as one table (user 2026-11-17): tabs, Undo, timed out ==
    'Time left / answer': {
        'en': 'Time left / answer',
        'de': 'Verbleibend / Antwort'},
    'tab|Open': {
        'en': 'tab|Open',
        'de': 'Offen'},
    'tab|Allowed': {
        'en': 'tab|Allowed',
        'de': 'Erlaubt'},
    'tab|Refused': {
        'en': 'tab|Refused',
        'de': 'Abgelehnt'},
    'tab|Timed out': {
        'en': 'tab|Timed out',
        'de': 'Zeit abgelaufen'},
    'tab|All': {
        'en': 'tab|All',
        'de': 'Alle'},
    'refused: {why}': {
        'en': 'refused: {why}',
        'de': 'abgelehnt: {why}'},
    'Questions from every host': {
        'en': 'Questions from every host',
        'de': 'Rückfragen aller Hosts'},
    'timed out - still answerable': {
        'en': 'timed out - still answerable',
        'de': 'Zeit abgelaufen - noch beantwortbar'},
    'timed out': {
        'en': 'timed out',
        'de': 'Zeit abgelaufen'},
    'Refused now and at every later start of this project, without a question (Ctrl+Shift+K)': {
        'en': 'Refused now and at every later start of this project, without a question (Ctrl+Shift+K)',
        'de': 'Jetzt und bei jedem späteren Start dieses Projekts abgelehnt, ohne Rückfrage (Strg+Umschalt+K)'},
    'Which questions': {
        'en': 'Which questions',
        'de': 'Welche Rückfragen'},
    'Forget what the run decided: its next try is asked again': {
        'en': 'Forget what the run decided: its next try is asked again',
        'de': 'Vergessen, was der Lauf entschieden hat: Bei seinem nächsten Versuch wird wieder gefragt'},
    'Take back the answer just given': {
        'en': 'Take back the answer just given',
        'de': 'Die eben gegebene Antwort zurücknehmen'},
    'A request waits up to {seconds} seconds for your answer (a page to open: until answered), then fails; allowed later under Timed out, its next try goes through. A click answers at once (Undo takes it back), Allowed and Refused change it. A deny holds for the run, “always” for the project.': {
        'en': 'A request waits up to {seconds} seconds for your answer (a page to open: until answered), then fails; allowed later under Timed out, its next try goes through. A click answers at once (Undo takes it back), Allowed and Refused change it. A deny holds for the run, “always” for the project.',
        'de': 'Eine Anfrage wartet bis zu {seconds} Sekunden auf Ihre Antwort (eine zu öffnende Seite: bis zur Antwort), dann scheitert sie; später unter Zeit abgelaufen erlaubt, klappt ihr nächster Versuch. Ein Klick antwortet sofort (Rückgängig nimmt es zurück), Erlaubt und Abgelehnt ändern es. Eine Ablehnung gilt für den Lauf, „immer“ für das Projekt.'},
    'Answered already: change it with Allow, Deny or Ask again where they are offered.': {
        'en': 'Answered already: change it with Allow, Deny or Ask again where they are offered.',
        'de': 'Schon beantwortet: Ändern Sie es mit Erlauben, Ablehnen oder Wieder fragen, wo sie angeboten werden.'},
    'Not possible for this answer.': {
        'en': 'Not possible for this answer.',
        'de': 'Für diese Antwort nicht möglich.'},
    'Undone for the run; “always” stays remembered for the project until you forget it under Inspection › Remembered.': {
        'en': 'Undone for the run; “always” stays remembered for the project until you forget it under Inspection › Remembered.',
        'de': 'Für den Lauf rückgängig gemacht; „immer“ bleibt für das Projekt gemerkt, bis Sie es unter Inspektion › Gemerkt vergessen.'},
    'Undone.': {
        'en': 'Undone.',
        'de': 'Rückgängig gemacht.'},
    'Undoing…': {
        'en': 'Undoing…',
        'de': 'Wird rückgängig gemacht…'},
    '({count} waiting on other hosts)': {
        'en': '({count} waiting on other hosts)',
        'de': '({count} warten auf anderen Hosts)'},
    "Not possible for this refusal (its reason, the security mode or the administrator's policy).": {
        'en': "Not possible for this refusal (its reason, the security mode or the administrator's policy).",
        'de': 'Für diese Ablehnung nicht möglich (ihr Grund, der Sicherheitsmodus oder die Richtlinie des Administrators).'},
    'Still open: its next try waits for your answer.': {
        'en': 'Still open: its next try waits for your answer.',
        'de': 'Noch offen: Sein nächster Versuch wartet auf Ihre Antwort.'},
    'Not answered: {why}': {
        'en': 'Not answered: {why}',
        'de': 'Nicht beantwortet: {why}'},
    'asked again': {
        'en': 'asked again',
        'de': 'erneut gefragt'},
    'Nothing here.': {
        'en': 'Nothing here.',
        'de': 'Hier ist nichts.'},
    'Wait for an answer': {
        'en': 'Wait for an answer',
        'de': 'Auf eine Antwort warten'},
    "A sandbox's request waits this long for your answer to its question, for every start (ask_timeout in {path}; --ask-timeout wins). Unanswered by then, the request fails and the question stays open (Approvals › Timed out): allowed later, the next try goes through. Keep the question interval short.": {
        'en': "A sandbox's request waits this long for your answer to its question, for every start (ask_timeout in {path}; --ask-timeout wins). Unanswered by then, the request fails and the question stays open (Approvals › Timed out): allowed later, the next try goes through. Keep the question interval short.",
        'de': 'So lange wartet die Anfrage einer Sandbox auf Ihre Antwort zu ihrer Rückfrage, für jeden Start (ask_timeout in {path}; --ask-timeout geht vor). Bis dahin unbeantwortet, scheitert die Anfrage und die Rückfrage bleibt offen (Freigaben › Zeit abgelaufen): später erlaubt, klappt der nächste Versuch. Halten Sie das Abfrage-Intervall kurz.'},
    # == the System monitor page (monitor_page.py) ==
    'System monitor': {
        'en': 'System monitor',
        'de': 'Systemmonitor'},
    "What the running sandboxes use now and over time: CPU, memory of the limit, disk IO, network and processes per run and per project, the host's totals, warnings with what helps.": {
        'en': "What the running sandboxes use now and over time: CPU, memory of the limit, disk IO, network and processes per run and per project, the host's totals, warnings with what helps.",
        'de': 'Was die laufenden Sandboxen jetzt und im Verlauf verbrauchen: CPU, Speicher gemessen am Limit, Platten-IO, Netzwerk und Prozesse pro Lauf und pro Projekt, die Summen des Hosts, Warnungen mit dem, was hilft.'},
    'Sort by memory to see what holds the most; select a run for its history.': {
        'en': 'Sort by memory to see what holds the most; select a run for its history.',
        'de': 'Sortieren Sie nach Speicher, um zu sehen, was am meisten belegt; wählen Sie einen Lauf für seinen Verlauf.'},
    'CPU': {
        'en': 'CPU',
        'de': 'CPU'},
    'Disk IO': {
        'en': 'Disk IO',
        'de': 'Platten-IO'},
    'Trend': {
        'en': 'Trend',
        'de': 'Verlauf'},
    'What to do': {
        'en': 'What to do',
        'de': 'Was zu tun ist'},
    'memory near the limit': {
        'en': 'memory near the limit',
        'de': 'Speicher nahe dem Limit'},
    'out of memory: the kernel ended processes': {
        'en': 'out of memory: the kernel ended processes',
        'de': 'Speicher voll: der Kernel beendete Prozesse'},
    'held back by the CPU limit': {
        'en': 'held back by the CPU limit',
        'de': 'vom CPU-Limit gebremst'},
    'waiting for the disk (IO pressure)': {
        'en': 'waiting for the disk (IO pressure)',
        'de': 'wartet auf die Platte (IO-Druck)'},
    'idle, holding memory': {
        'en': 'idle, holding memory',
        'de': 'untätig, belegt Speicher'},
    'processes and threads near the limit': {
        'en': 'processes and threads near the limit',
        'de': 'Prozesse und Threads nahe dem Limit'},
    'the host is low on memory': {
        'en': 'the host is low on memory',
        'de': 'der Host hat wenig freien Speicher'},
    'the host is swapping': {
        'en': 'the host is swapping',
        'de': 'der Host lagert aus'},
    '1 hour': {
        'en': '1 hour',
        'de': '1 Stunde'},
    '24 hours': {
        'en': '24 hours',
        'de': '24 Stunden'},
    '7 days': {
        'en': '7 days',
        'de': '7 Tage'},
    '30 days': {
        'en': '30 days',
        'de': '30 Tage'},
    '{hours} h': {
        'en': '{hours} h',
        'de': '{hours} h'},
    '{minutes} min': {
        'en': '{minutes} min',
        'de': '{minutes} min'},
    'The runs of this machine, or of a host (over SSH)': {
        'en': 'The runs of this machine, or of a host (over SSH)',
        'de': 'Die Läufe dieses Rechners oder eines Hosts (über SSH)'},
    'This host': {
        'en': 'This host',
        'de': 'Dieser Host'},
    'Look again now, measuring runs without a recent record': {
        'en': 'Look again now, measuring runs without a recent record',
        'de': 'Jetzt erneut nachsehen und Läufe ohne aktuelle Aufzeichnung messen'},
    'Runs by project': {
        'en': 'Runs by project',
        'de': 'Läufe nach Projekt'},
    'Do what it suggests…': {
        'en': 'Do what it suggests…',
        'de': 'Vorschlag ausführen…'},
    'Stop run…': {
        'en': 'Stop run…',
        'de': 'Lauf stoppen…'},
    '{name} uses {used} of {limit} GiB': {
        'en': '{name} uses {used} of {limit} GiB',
        'de': '{name} belegt {used} von {limit} GiB'},
    'Raise --memory to {value}: peak {peak} of {limit} GiB with {count} throttling events': {
        'en': 'Raise --memory to {value}: peak {peak} of {limit} GiB with {count} throttling events',
        'de': '--memory auf {value} anheben: Spitze {peak} von {limit} GiB mit {count} Drosselungen'},
    'The kernel ended {count} processes of {name} for lack of memory': {
        'en': 'The kernel ended {count} processes of {name} for lack of memory',
        'de': 'Der Kernel beendete {count} Prozesse von {name} wegen Speichermangels'},
    '{name} is held back by its CPU limit ({limit} CPUs) in {percent} % of the periods': {
        'en': '{name} is held back by its CPU limit ({limit} CPUs) in {percent} % of the periods',
        'de': '{name} wird in {percent} % der Perioden von seinem CPU-Limit ({limit} CPUs) gebremst'},
    'Raise --cpus to {value}: held back in {percent} % of the periods for {duration}': {
        'en': 'Raise --cpus to {value}: held back in {percent} % of the periods for {duration}',
        'de': '--cpus auf {value} anheben: seit {duration} in {percent} % der Perioden gebremst'},
    '{name} waits for the disk {percent} % of the time': {
        'en': '{name} waits for the disk {percent} % of the time',
        'de': '{name} wartet {percent} % der Zeit auf die Platte'},
    'The disk holds it back: run fewer builds or tests at once, keep caches in /tmp (in RAM), or move the workspace to a faster disk': {
        'en': 'The disk holds it back: run fewer builds or tests at once, keep caches in /tmp (in RAM), or move the workspace to a faster disk',
        'de': 'Die Platte bremst ihn: weniger Builds oder Tests gleichzeitig ausführen, Caches in /tmp (im RAM) halten oder den Arbeitsordner auf eine schnellere Platte legen'},
    '{name} has been idle for {duration} and holds {memory} GiB': {
        'en': '{name} has been idle for {duration} and holds {memory} GiB',
        'de': '{name} ist seit {duration} untätig und belegt {memory} GiB'},
    'Stop idle run {name}: {memory} GiB for {duration}; it is not kept: what runs in it ends for good': {
        'en': 'Stop idle run {name}: {memory} GiB for {duration}; it is not kept: what runs in it ends for good',
        'de': 'Untätigen Lauf {name} stoppen: {memory} GiB seit {duration}; er wird nicht aufbewahrt: was darin läuft, '
              'endet endgültig'},
    'Stop idle run {name}: {memory} GiB for {duration}': {
        'en': 'Stop idle run {name}: {memory} GiB for {duration}',
        'de': 'Untätigen Lauf {name} stoppen: {memory} GiB seit {duration}'},
    '{name} has {current} processes and threads': {
        'en': '{name} has {current} processes and threads',
        'de': '{name} hat {current} Prozesse und Threads'},
    '{current} processes and threads without a limit: a runaway?': {
        'en': '{current} processes and threads without a limit: a runaway?',
        'de': '{current} Prozesse und Threads ohne Limit: ein Ausreißer?'},
    'The host has {available} of {total} GiB free': {
        'en': 'The host has {available} of {total} GiB free',
        'de': 'Der Host hat {available} von {total} GiB frei'},
    'Stop idle runs, or start the next ones with a smaller --memory': {
        'en': 'Stop idle runs, or start the next ones with a smaller --memory',
        'de': 'Untätige Läufe stoppen oder die nächsten mit kleinerem --memory starten'},
    'The host is swapping ({rate} pages a second)': {
        'en': 'The host is swapping ({rate} pages a second)',
        'de': 'Der Host lagert aus ({rate} Seiten pro Sekunde)'},
    'It runs slowly: stop idle runs or lower their --memory': {
        'en': 'It runs slowly: stop idle runs or lower their --memory',
        'de': 'Er läuft langsam: untätige Läufe stoppen oder ihr --memory senken'},
    'No history recorded in this window yet.': {
        'en': 'No history recorded in this window yet.',
        'de': 'In diesem Zeitraum ist noch kein Verlauf aufgezeichnet.'},
    'CPU %': {
        'en': 'CPU %',
        'de': 'CPU %'},
    'CPU {percent} % of {cpus}': {
        'en': 'CPU {percent} % of {cpus}',
        'de': 'CPU {percent} % von {cpus}'},
    'load {load}': {
        'en': 'load {load}',
        'de': 'Last {load}'},
    'memory free {free} of {total} GiB': {
        'en': 'memory free {free} of {total} GiB',
        'de': 'Speicher frei {free} von {total} GiB'},
    'swap {used} of {total} GiB': {
        'en': 'swap {used} of {total} GiB',
        'de': 'Auslagerung {used} von {total} GiB'},
    'disk {read} read, {written} written': {
        'en': 'disk {read} read, {written} written',
        'de': 'Platte {read} gelesen, {written} geschrieben'},
    '{host}: {values}': {
        'en': '{host}: {values}',
        'de': '{host}: {values}'},
    '{name}: CPUs and memory, the last {window}': {
        'en': '{name}: CPUs and memory, the last {window}',
        'de': '{name}: CPUs und Speicher, die letzten {window}'},
    'Choose a warning that suggests raising a limit or stopping a run.': {
        'en': 'Choose a warning that suggests raising a limit or stopping a run.',
        'de': 'Wählen Sie eine Warnung, die ein höheres Limit oder das Stoppen eines Laufs vorschlägt.'},
    'Choose a run.': {
        'en': 'Choose a run.',
        'de': 'Wählen Sie einen Lauf.'},
    'Raise a limit': {
        'en': 'Raise a limit',
        'de': 'Limit anheben'},
    'Raise --memory to {value}, or run fewer things at once': {
        'en': 'Raise --memory to {value}, or run fewer things at once',
        'de': '--memory auf {value} anheben oder weniger gleichzeitig ausführen'},
    'Run fewer things at once': {
        'en': 'Run fewer things at once',
        'de': 'Weniger gleichzeitig ausführen'},
    '{name}: processes and threads {current} of {limit}': {
        'en': '{name}: processes and threads {current} of {limit}',
        'de': '{name}: Prozesse und Threads {current} von {limit}'},
    'Raise --pids to {value}: processes and threads {current} of {limit}': {
        'en': 'Raise --pids to {value}: processes and threads {current} of {limit}',
        'de': '--pids auf {value} anheben: Prozesse und Threads {current} von {limit}'},
    'No sandbox is running.': {
        'en': 'No sandbox is running.',
        'de': 'Keine Sandbox läuft.'},
    '{count} running, sampled every {seconds} s': {
        'en': '{count} running, sampled every {seconds} s',
        'de': '{count} laufen, gemessen alle {seconds} s'},
    '{name}: CPUs and memory of its runs, the last {window}': {
        'en': '{name}: CPUs and memory of its runs, the last {window}',
        'de': '{name}: CPUs und Speicher seiner Läufe, die letzten {window}'},
    '{host}: CPU busy and free memory, the last {window}': {
        'en': '{host}: CPU busy and free memory, the last {window}',
        'de': '{host}: CPU-Auslastung und freier Speicher, die letzten {window}'},
    'Raise {option} of {name} to {value} for the rest of its run? It may then use more of that host.': {
        'en': 'Raise {option} of {name} to {value} for the rest of its run? It may then use more of that host.',
        'de': '{option} von {name} für den Rest des Laufs auf {value} anheben? Er kann dann mehr von diesem Host nutzen.'},
    'Stop {name}? What runs in it ends.': {
        'en': 'Stop {name}? What runs in it ends.',
        'de': '{name} stoppen? Was darin läuft, endet.'},
    'Could not read what runs: {error}': {
        'en': 'Could not read what runs: {error}',
        'de': 'Was läuft, konnte nicht gelesen werden: {error}'},
    'Free memory': {
        'en': 'Free memory',
        'de': 'Freier Speicher'},
    'Limit raised': {
        'en': 'Limit raised',
        'de': 'Limit angehoben'},
    'Stopped': {
        'en': 'Stopped',
        'de': 'Gestoppt'},
    '(no project)': {
        'en': '(no project)',
        'de': '(kein Projekt)'},
    # == the guide's questions for the Bridge part (guide.py) ==
    "A running agent session of this machine (sandbox-ai list): the bridge is made once it and this board's start run.": {
        'en': "A running agent session of this machine (sandbox-ai list): the bridge is made once it and this board's start run.",
        'de': 'Eine laufende Agenten-Sitzung dieses Rechners (sandbox-ai list): Die Brücke wird angelegt, sobald sie und der Start dieses Boards laufen.'},
    'Who reaches whom: an observer of this agent reaches it, a helper is reached by it.': {
        'en': 'Who reaches whom: an observer of this agent reaches it, a helper is reached by it.',
        'de': 'Wer wen erreicht: Ein Beobachter dieses Agenten erreicht ihn, ein Helfer wird von ihm erreicht.'},
    "Notes into the other's inbox; more (ask, files, the observer's actions) in the properties.": {
        'en': "Notes into the other's inbox; more (ask, files, the observer's actions) in the properties.",
        'de': 'Notizen in den Posteingang der anderen; mehr (ask, Dateien, die Aktionen des Beobachters) in den Eigenschaften.'},
    'The session that reaches the other observes it and alerts you.': {
        'en': 'The session that reaches the other observes it and alerts you.',
        'de': 'Die erreichende Sitzung beobachtet die andere und alarmiert Sie.'},
    # == the Board's Bridge part (board.py, board_view.py) ==
    'this agent reaches the other session': {
        'en': 'this agent reaches the other session',
        'de': 'dieser Agent erreicht die andere Sitzung'},
    'the other session reaches this agent': {
        'en': 'the other session reaches this agent',
        'de': 'die andere Sitzung erreicht diesen Agenten'},
    'Bridge: it may reach the session {peer} ({caps})': {
        'en': 'Bridge: it may reach the session {peer} ({caps})',
        'de': 'Brücke: Er darf die Sitzung {peer} erreichen ({caps})'},
    'Bridge: the session {peer} may reach it ({caps})': {
        'en': 'Bridge: the session {peer} may reach it ({caps})',
        'de': 'Brücke: Die Sitzung {peer} darf ihn erreichen ({caps})'},
    "Another running session of this machine the agent reaches, or that reaches it, through a session bridge (sandbox-ai bridge): message, ask, files, watch. Made once the board's start runs, after you confirm its warnings; not written into the project file": {
        'en': "Another running session of this machine the agent reaches, or that reaches it, through a session bridge (sandbox-ai bridge): message, ask, files, watch. Made once the board's start runs, after you confirm its warnings; not written into the project file",
        'de': 'Eine andere laufende Sitzung dieses Rechners, die der Agent über eine Sitzungsbrücke erreicht oder die ihn erreicht (sandbox-ai bridge): message, ask, Dateien, watch. Angelegt, sobald der Start des Boards läuft, nachdem Sie ihre Warnungen bestätigt haben; nicht in die Projektdatei geschrieben'},
    'Bridge: choose the running session it joins; without one no bridge is made.': {
        'en': 'Bridge: choose the running session it joins; without one no bridge is made.',
        'de': 'Brücke: Wählen Sie die laufende Sitzung, mit der sie verbindet; ohne sie wird keine Brücke angelegt.'},
    'Bridge: {agent} reads its MCP servers only when it starts, so it does not see a bridge made after its start (Claude Code does).': {
        'en': 'Bridge: {agent} reads its MCP servers only when it starts, so it does not see a bridge made after its start (Claude Code does).',
        'de': 'Brücke: {agent} liest seine MCP-Server nur beim Start und sieht daher keine Brücke, die nach seinem Start angelegt wird (Claude Code schon).'},
    'Bridge to {peer}: {problem}': {
        'en': 'Bridge to {peer}: {problem}',
        'de': 'Brücke zu {peer}: {problem}'},
    'both ways': {
        'en': 'both ways',
        'de': 'in beide Richtungen'},
    'Other session': {
        'en': 'Other session',
        'de': 'Andere Sitzung'},
    'Direction': {
        'en': 'Direction',
        'de': 'Richtung'},
    "The board's bridges are made once {name} and the other sessions run; you confirm each.": {
        'en': "The board's bridges are made once {name} and the other sessions run; you confirm each.",
        'de': 'Die Brücken des Boards werden angelegt, sobald {name} und die anderen Sitzungen laufen; Sie bestätigen jede.'},
    "The board's bridge {a} → {b} was not made: {error}": {
        'en': "The board's bridge {a} → {b} was not made: {error}",
        'de': 'Die Brücke {a} → {b} des Boards wurde nicht angelegt: {error}'},
    # == session bridges (bridges.py, bridges_view.py): sandbox-ai bridge on the Sessions page and in the activity ==
    'bridge': {
        'en': 'bridge',
        'de': 'Brücke'},
    'resources': {
        'en': 'resources',
        'de': 'Ressourcen'},
    'active': {
        'en': 'active',
        'de': 'aktiv'},
    'suspended': {
        'en': 'suspended',
        'de': 'ausgesetzt'},
    'revoked': {
        'en': 'revoked',
        'de': 'zurückgenommen'},
    'ended': {
        'en': 'ended',
        'de': 'beendet'},
    'failed': {
        'en': 'failed',
        'de': 'fehlgeschlagen'},
    'planned': {
        'en': 'planned',
        'de': 'geplant'},
    'Until: 30m, 2h, 1d, HH:MM or an ISO time (empty: until either session ends)': {
        'en': 'Until: 30m, 2h, 1d, HH:MM or an ISO time (empty: until either session ends)',
        'de': 'Bis: 30m, 2h, 1d, HH:MM oder eine ISO-Zeit (leer: bis eine der Sitzungen endet)'},
    'bridged ({count})': {
        'en': 'bridged ({count})',
        'de': 'verbunden ({count})'},
    'info': {
        'en': 'info',
        'de': 'Info'},
    'critical': {
        'en': 'critical',
        'de': 'kritisch'},
    'the first call of each tool': {
        'en': 'the first call of each tool',
        'de': 'den ersten Aufruf jedes Werkzeugs'},
    'every call': {
        'en': 'every call',
        'de': 'jeden Aufruf'},
    'never (writes are asked all the same)': {
        'en': 'never (writes are asked all the same)',
        'de': 'nie (Schreibzugriffe werden trotzdem gefragt)'},
    'Calls per minute': {
        'en': 'Calls per minute',
        'de': 'Aufrufe pro Minute'},
    'calls per minute from each side (1 to 600)': {
        'en': 'calls per minute from each side (1 to 600)',
        'de': 'Aufrufe pro Minute von jeder Seite (1 bis 600)'},
    'Largest message': {
        'en': 'Largest message',
        'de': 'Größte Nachricht'},
    'one message, question or answer: bytes, or with k or m (256 to 256k)': {
        'en': 'one message, question or answer: bytes, or with k or m (256 to 256k)',
        'de': 'eine Nachricht, Frage oder Antwort: Bytes, oder mit k oder m (256 bis 256k)'},
    'Answer within (seconds)': {
        'en': 'Answer within (seconds)',
        'de': 'Antwort innerhalb (Sekunden)'},
    "how long ask waits for the peer's answer (5 to 1800)": {
        'en': "how long ask waits for the peer's answer (5 to 1800)",
        'de': 'wie lange ask auf die Antwort der Gegenseite wartet (5 bis 1800)'},
    'Volume per day': {
        'en': 'Volume per day',
        'de': 'Menge pro Tag'},
    'bytes across it per day, or with k, m, g (64k to 16g)': {
        'en': 'bytes across it per day, or with k, m, g (64k to 16g)',
        'de': 'Bytes über sie pro Tag, oder mit k, m, g (64k bis 16g)'},
    '{what}: bytes, or with k, m or g': {
        'en': '{what}: bytes, or with k, m or g',
        'de': '{what}: Bytes, oder mit k, m oder g'},
    'bridged with {peer}': {
        'en': 'bridged with {peer}',
        'de': 'verbunden mit {peer}'},
    'bridge {id} revoked': {
        'en': 'bridge {id} revoked',
        'de': 'Brücke {id} zurückgenommen'},
    'bridge {id} resumed by you': {
        'en': 'bridge {id} resumed by you',
        'de': 'Brücke {id} von Ihnen fortgesetzt'},
    'bridge {id} suspended: {reason}': {
        'en': 'bridge {id} suspended: {reason}',
        'de': 'Brücke {id} ausgesetzt: {reason}'},
    'bridge {id} ended: {reason}': {
        'en': 'bridge {id} ended: {reason}',
        'de': 'Brücke {id} beendet: {reason}'},
    'bridge {id}: message from {a} to {b} ({n} bytes)': {
        'en': 'bridge {id}: message from {a} to {b} ({n} bytes)',
        'de': 'Brücke {id}: Nachricht von {a} an {b} ({n} Bytes)'},
    'bridge {id}: question from {a} to {b}': {
        'en': 'bridge {id}: question from {a} to {b}',
        'de': 'Brücke {id}: Frage von {a} an {b}'},
    'bridge {id}: {a} answered a question of {b}': {
        'en': 'bridge {id}: {a} answered a question of {b}',
        'de': 'Brücke {id}: {a} hat eine Frage von {b} beantwortet'},
    'bridge {id}: {a} read {path} of {b} ({n} bytes)': {
        'en': 'bridge {id}: {a} read {path} of {b} ({n} bytes)',
        'de': 'Brücke {id}: {a} hat {path} von {b} gelesen ({n} Bytes)'},
    'bridge {id}: {a} asks to write {path} of {b}': {
        'en': 'bridge {id}: {a} asks to write {path} of {b}',
        'de': 'Brücke {id}: {a} möchte {path} von {b} schreiben'},
    'bridge {id}: write of {path} refused': {
        'en': 'bridge {id}: write of {path} refused',
        'de': 'Brücke {id}: Schreiben von {path} abgelehnt'},
    'bridge {id}: {a} wrote {path} of {b} ({n} bytes, allowed by you)': {
        'en': 'bridge {id}: {a} wrote {path} of {b} ({n} bytes, allowed by you)',
        'de': 'Brücke {id}: {a} hat {path} von {b} geschrieben ({n} Bytes, von Ihnen erlaubt)'},
    'bridge {id}: alert ({severity}) by {a} about {b}: {text}': {
        'en': 'bridge {id}: alert ({severity}) by {a} about {b}: {text}',
        'de': 'Brücke {id}: Alarm ({severity}) von {a} über {b}: {text}'},
    'bridge {id}: hint from observer {a} to {b}': {
        'en': 'bridge {id}: hint from observer {a} to {b}',
        'de': 'Brücke {id}: Hinweis von Beobachter {a} an {b}'},
    'bridge {id}: observer {a} cut the network of {b}': {
        'en': 'bridge {id}: observer {a} cut the network of {b}',
        'de': 'Brücke {id}: Beobachter {a} hat das Netz von {b} gekappt'},
    'bridge {id}: observer {a} paused {b}': {
        'en': 'bridge {id}: observer {a} paused {b}',
        'de': 'Brücke {id}: Beobachter {a} hat {b} pausiert'},
    'the kill switch of {a} holds ({mode})': {
        'en': 'the kill switch of {a} holds ({mode})',
        'de': 'der Kill-Switch von {a} hält ({mode})'},
    'a canary of {a} went off': {
        'en': 'a canary of {a} went off',
        'de': 'ein Canary von {a} hat angeschlagen'},
    'observer {a} cut the network of {b}': {
        'en': 'observer {a} cut the network of {b}',
        'de': 'Beobachter {a} hat das Netz von {b} gekappt'},
    '{a} has ended': {
        'en': '{a} has ended',
        'de': '{a} hat geendet'},
    'its time ran out ({time})': {
        'en': 'its time ran out ({time})',
        'de': 'seine Zeit ist abgelaufen ({time})'},
    'revoked by you (sandbox-ai bridge revoke)': {
        'en': 'revoked by you (sandbox-ai bridge revoke)',
        'de': 'von Ihnen zurückgenommen (sandbox-ai bridge revoke)'},
    'the broker was stopped': {
        'en': 'the broker was stopped',
        'de': 'der Vermittler wurde beendet'},
    'it never finished starting': {
        'en': 'it never finished starting',
        'de': 'sie ist nie fertig gestartet'},
    'its broker had ended without closing it (killed, or the machine restarted)': {
        'en': 'its broker had ended without closing it (killed, or the machine restarted)',
        'de': 'ihr Vermittler hatte geendet, ohne sie zu schließen (beendet oder der Rechner wurde neu gestartet)'},
    'its broker is gone without closing it: Revoke… closes what it left': {
        'en': 'its broker is gone without closing it: Revoke… closes what it left',
        'de': 'ihr Vermittler ist weg, ohne sie zu schließen: Zurücknehmen… schließt, was er hinterlassen hat'},
    'nothing was heard from {host} for {n} s (the connection is gone)': {
        'en': 'nothing was heard from {host} for {n} s (the connection is gone)',
        'de': 'von {host} kam {n} s lang nichts (die Verbindung ist weg)'},
    'bridge {id} {a} -> {b}: {caps}': {
        'en': 'bridge {id} {a} -> {b}: {caps}',
        'de': 'Brücke {id} {a} -> {b}: {caps}'},
    '{path}: control characters and paths longer than 4096 characters are not taken': {
        'en': '{path}: control characters and paths longer than 4096 characters are not taken',
        'de': '{path}: Steuerzeichen und Pfade über 4096 Zeichen werden nicht genommen'},
    "{path}: a comma cannot be in a bridge's path": {
        'en': "{path}: a comma cannot be in a bridge's path",
        'de': '{path}: Ein Komma kann nicht in einem Pfad einer Brücke stehen'},
    "{path}: '..' is never followed": {
        'en': "{path}: '..' is never followed",
        'de': "{path}: Einem '..' wird nie gefolgt"},
    '{path}: .git is never reached through a bridge': {
        'en': '{path}: .git is never reached through a bridge',
        'de': '{path}: .git wird über eine Brücke nie erreicht'},
    'Choose at least one capability.': {
        'en': 'Choose at least one capability.',
        'de': 'Wählen Sie mindestens eine Fähigkeit.'},
    '{what}: a whole number': {
        'en': '{what}: a whole number',
        'de': '{what}: eine ganze Zahl'},
    'Choose both sessions.': {
        'en': 'Choose both sessions.',
        'de': 'Wählen Sie beide Sitzungen.'},
    'it may reach {peer}: {caps}': {
        'en': 'it may reach {peer}: {caps}',
        'de': 'sie darf {peer} erreichen: {caps}'},
    '{peer} may reach it: {caps}': {
        'en': '{peer} may reach it: {caps}',
        'de': '{peer} darf sie erreichen: {caps}'},
    'Bridge {id} ({state}): {what}': {
        'en': 'Bridge {id} ({state}): {what}',
        'de': 'Brücke {id} ({state}): {what}'},
    '{path} is not in the workspace of the other session ({workspace}): a path is relative to it': {
        'en': '{path} is not in the workspace of the other session ({workspace}): a path is relative to it',
        'de': '{path} liegt nicht im Arbeitsordner der anderen Sitzung ({workspace}): Ein Pfad ist relativ zu ihm'},
    'A bridge joins two different sessions.': {
        'en': 'A bridge joins two different sessions.',
        'de': 'Eine Brücke verbindet zwei verschiedene Sitzungen.'},
    '(suspended)': {
        'en': '(suspended)',
        'de': '(ausgesetzt)'},
    'back: {caps}': {
        'en': 'back: {caps}',
        'de': 'zurück: {caps}'},
    '{a} may reach {b}: {caps}': {
        'en': '{a} may reach {b}: {caps}',
        'de': '{a} darf {b} erreichen: {caps}'},
    'Asks you about: {mode}; every write with its diff.': {
        'en': 'Asks you about: {mode}; every write with its diff.',
        'de': 'Fragt Sie nach: {mode}; jedem Schreibzugriff mit seinem Diff.'},
    'Bridge {id}: {state}': {
        'en': 'Bridge {id}: {state}',
        'de': 'Brücke {id}: {state}'},
    '{a} -> {b}: {caps}': {
        'en': '{a} -> {b}: {caps}',
        'de': '{a} -> {b}: {caps}'},
    'Ask: {mode}; limits: {limits}': {
        'en': 'Ask: {mode}; limits: {limits}',
        'de': 'Fragen: {mode}; Grenzen: {limits}'},
    'Calls: {calls}; today {bytes} bytes': {
        'en': 'Calls: {calls}; today {bytes} bytes',
        'de': 'Aufrufe: {calls}; heute {bytes} Bytes'},
    'Select a bridge first.': {
        'en': 'Select a bridge first.',
        'de': 'Wählen Sie zuerst eine Brücke.'},
    'New bridge': {
        'en': 'New bridge',
        'de': 'Neue Brücke'},
    'Bridge {id} is active: {a} and {b} see each other as MCP servers bridge-….': {
        'en': 'Bridge {id} is active: {a} and {b} see each other as MCP servers bridge-….',
        'de': 'Brücke {id} ist aktiv: {a} und {b} sehen einander als MCP-Server bridge-….'},
    'one path per line, relative to its workspace (. for all of it)': {
        'en': 'one path per line, relative to its workspace (. for all of it)',
        'de': 'ein Pfad pro Zeile, relativ zu ihrem Arbeitsordner (. für den ganzen)'},
    'Choose folder…': {
        'en': 'Choose folder…',
        'de': 'Ordner wählen…'},
    "A folder of the other session's workspace (the path is taken relative to it)": {
        'en': "A folder of the other session's workspace (the path is taken relative to it)",
        'de': 'Ein Ordner im Arbeitsordner der anderen Sitzung (der Pfad wird relativ zu ihm genommen)'},
    "A folder of the other session's workspace": {
        'en': "A folder of the other session's workspace",
        'de': 'Ein Ordner im Arbeitsordner der anderen Sitzung'},
    'Session A (reaches B)': {
        'en': 'Session A (reaches B)',
        'de': 'Sitzung A (erreicht B)'},
    'Session B': {
        'en': 'Session B',
        'de': 'Sitzung B'},
    'What A may do to B': {
        'en': 'What A may do to B',
        'de': 'Was A mit B tun darf'},
    'Send messages (message)': {
        'en': 'Send messages (message)',
        'de': 'Nachrichten senden (message)'},
    "A sends B's agent a note; B reads it with its bridge's inbox tool": {
        'en': "A sends B's agent a note; B reads it with its bridge's inbox tool",
        'de': 'A schickt dem Agenten von B eine Notiz; B liest sie mit dem inbox-Werkzeug seiner Brücke'},
    'Ask questions and wait for the answer (ask)': {
        'en': 'Ask questions and wait for the answer (ask)',
        'de': 'Fragen stellen und auf die Antwort warten (ask)'},
    "A asks B's agent and waits for its answer (with a timeout and size limits)": {
        'en': "A asks B's agent and waits for its answer (with a timeout and size limits)",
        'de': 'A fragt den Agenten von B und wartet auf seine Antwort (mit Zeit- und Größengrenzen)'},
    'Read files': {
        'en': 'Read files',
        'de': 'Dateien lesen'},
    'Write files': {
        'en': 'Write files',
        'de': 'Dateien schreiben'},
    'Read files (files:ro)': {
        'en': 'Read files (files:ro)',
        'de': 'Dateien lesen (files:ro)'},
    'Write files (files:rw)': {
        'en': 'Write files (files:rw)',
        'de': 'Dateien schreiben (files:rw)'},
    'Observe B (watch)': {
        'en': 'Observe B (watch)',
        'de': 'B beobachten (watch)'},
    "A sees B's activity, a summary of its LLM traffic, the changes in its workspace and its terminal, and may alert you": {
        'en': "A sees B's activity, a summary of its LLM traffic, the changes in its workspace and its terminal, and may alert you",
        'de': 'A sieht die Aktivität von B, eine Zusammenfassung seines LLM-Verkehrs, die Änderungen in seinem Arbeitsordner und sein Terminal, und darf Sie alarmieren'},
    'The observer may': {
        'en': 'The observer may',
        'de': 'Der Beobachter darf'},
    'Both directions (B may do the same to A)': {
        'en': 'Both directions (B may do the same to A)',
        'de': 'Beide Richtungen (B darf dasselbe mit A)'},
    "--both: B gets the same capabilities over A; its paths are in A's workspace": {
        'en': "--both: B gets the same capabilities over A; its paths are in A's workspace",
        'de': '--both: B bekommt dieselben Fähigkeiten über A; seine Pfade liegen im Arbeitsordner von A'},
    '30m, 2h, 1d, HH:MM or an ISO time; empty: until either session ends': {
        'en': '30m, 2h, 1d, HH:MM or an ISO time; empty: until either session ends',
        'de': '30m, 2h, 1d, HH:MM oder eine ISO-Zeit; leer: bis eine der Sitzungen endet'},
    'Until': {
        'en': 'Until',
        'de': 'Bis'},
    'Which calls that move content across are asked on the Approvals page (--ask)': {
        'en': 'Which calls that move content across are asked on the Approvals page (--ask)',
        'de': 'Welche Aufrufe, die Inhalte hinüberbringen, auf der Seite Freigaben gefragt werden (--ask)'},
    'Ask you about': {
        'en': 'Ask you about',
        'de': 'Sie fragen bei'},
    'Advanced: limits': {
        'en': 'Advanced: limits',
        'de': 'Erweitert: Grenzen'},
    'Check and create…': {
        'en': 'Check and create…',
        'de': 'Prüfen und anlegen…'},
    'The launcher checks the bridge and says its warnings first (sandbox-ai bridge add --dry-run); then you confirm': {
        'en': 'The launcher checks the bridge and says its warnings first (sandbox-ai bridge add --dry-run); then you confirm',
        'de': 'Der Launcher prüft die Brücke und nennt zuerst ihre Warnungen (sandbox-ai bridge add --dry-run); dann bestätigen Sie'},
    'The observer may: {actions}': {
        'en': 'The observer may: {actions}',
        'de': 'Der Beobachter darf: {actions}'},
    'Until {time}': {
        'en': 'Until {time}',
        'de': 'Bis {time}'},
    'Until either session ends (it is not restored on resume).': {
        'en': 'Until either session ends (it is not restored on resume).',
        'de': 'Bis eine der Sitzungen endet (beim Fortsetzen wird sie nicht wiederhergestellt).'},
    'Data can flow from a more restricted session to a less restricted one:': {
        'en': 'Data can flow from a more restricted session to a less restricted one:',
        'de': 'Daten können von einer stärker eingeschränkten Sitzung zu einer weniger eingeschränkten fließen:'},
    'Alerts:': {
        'en': 'Alerts:',
        'de': 'Alarme:'},
    'Newest calls and events:': {
        'en': 'Newest calls and events:',
        'de': 'Neueste Aufrufe und Ereignisse:'},
    'Bridges': {
        'en': 'Bridges',
        'de': 'Brücken'},
    'No bridge between running sessions. New bridge… lets one session reach another (message, ask, files, watch).': {
        'en': 'No bridge between running sessions. New bridge… lets one session reach another (message, ask, files, watch).',
        'de': 'Keine Brücke zwischen laufenden Sitzungen. Neue Brücke… lässt eine Sitzung eine andere erreichen (message, ask, files, watch).'},
    'A bridge joins two agent sessions of this machine that run; {count} run now.': {
        'en': 'A bridge joins two agent sessions of this machine that run; {count} run now.',
        'de': 'Eine Brücke verbindet zwei laufende Agenten-Sitzungen dieses Rechners; jetzt laufen {count}.'},
    'Asking your hosts for their running sessions: {hosts}…': {
        'en': 'Asking your hosts for their running sessions: {hosts}…',
        'de': 'Ihre Hosts werden nach ihren laufenden Sitzungen gefragt: {hosts}…'},
    'Bridge {id}': {
        'en': 'Bridge {id}',
        'de': 'Brücke {id}'},
    'The workspace of the other session is not known here: type the path.': {
        'en': 'The workspace of the other session is not known here: type the path.',
        'de': 'Der Arbeitsordner der anderen Sitzung ist hier nicht bekannt: Tippen Sie den Pfad.'},
    'Session A': {
        'en': 'Session A',
        'de': 'Sitzung A'},
    'Every write is asked on the Approvals page, with its diff, whatever the ask mode says. .git is never reached.': {
        'en': 'Every write is asked on the Approvals page, with its diff, whatever the ask mode says. .git is never reached.',
        'de': 'Jeder Schreibzugriff wird auf der Seite Freigaben mit seinem Diff gefragt, was auch immer die Fragen-Einstellung sagt. .git wird nie erreicht.'},
    'Alert you': {
        'en': 'Alert you',
        'de': 'Sie alarmieren'},
    'The observer raises an alert: a notification and a line on the bridge': {
        'en': 'The observer raises an alert: a notification and a line on the bridge',
        'de': 'Der Beobachter schlägt Alarm: eine Benachrichtigung und eine Zeile bei der Brücke'},
    'Give B a hint': {
        'en': 'Give B a hint',
        'de': 'B einen Hinweis geben'},
    "The observer puts a note into B's inbox": {
        'en': "The observer puts a note into B's inbox",
        'de': 'Der Beobachter legt eine Notiz in den Posteingang von B'},
    "Cut B's network": {
        'en': "Cut B's network",
        'de': 'Das Netz von B kappen'},
    "The observer pulls B's kill switch: only its model API stays reachable; the bridge is suspended": {
        'en': "The observer pulls B's kill switch: only its model API stays reachable; the bridge is suspended",
        'de': 'Der Beobachter zieht den Kill-Switch von B: Nur seine Modell-API bleibt erreichbar; die Brücke wird ausgesetzt'},
    'Pause B': {
        'en': 'Pause B',
        'de': 'B pausieren'},
    'The observer freezes B; only you resume it': {
        'en': 'The observer freezes B; only you resume it',
        'de': 'Der Beobachter friert B ein; nur Sie setzen B fort'},
    'The launcher also warns:': {
        'en': 'The launcher also warns:',
        'de': 'Der Launcher warnt außerdem:'},
    'Made {time}': {
        'en': 'Made {time}',
        'de': 'Angelegt {time}'},
    'until {time}': {
        'en': 'until {time}',
        'de': 'bis {time}'},
    'until either session ends': {
        'en': 'until either session ends',
        'de': 'bis eine der Sitzungen endet'},
    'observer actions: {actions}': {
        'en': 'observer actions: {actions}',
        'de': 'Aktionen des Beobachters: {actions}'},
    'sees MCP server {name}': {
        'en': 'sees MCP server {name}',
        'de': 'sieht den MCP-Server {name}'},
    'Bridge': {
        'en': 'Bridge',
        'de': 'Brücke'},
    'Between': {
        'en': 'Between',
        'de': 'Zwischen'},
    'A may': {
        'en': 'A may',
        'de': 'A darf'},
    'B may': {
        'en': 'B may',
        'de': 'B darf'},
    'New bridge…': {
        'en': 'New bridge…',
        'de': 'Neue Brücke…'},
    'Let one running session reach another: messages, questions, files, observing (sandbox-ai bridge add); checked and warned about first': {
        'en': 'Let one running session reach another: messages, questions, files, observing (sandbox-ai bridge add); checked and warned about first',
        'de': 'Eine laufende Sitzung eine andere erreichen lassen: Nachrichten, Fragen, Dateien, Beobachten (sandbox-ai bridge add); zuerst geprüft und gewarnt'},
    'The selected bridge: its grant both ways, state, limits, counters, alerts and newest calls (sandbox-ai bridge show)': {
        'en': 'The selected bridge: its grant both ways, state, limits, counters, alerts and newest calls (sandbox-ai bridge show)',
        'de': 'Die gewählte Brücke: was sie in beide Richtungen erlaubt, Zustand, Grenzen, Zähler, Alarme und neueste Aufrufe (sandbox-ai bridge show)'},
    'End the selected bridge now: both sessions lose it at once (sandbox-ai bridge revoke)': {
        'en': 'End the selected bridge now: both sessions lose it at once (sandbox-ai bridge revoke)',
        'de': 'Die gewählte Brücke jetzt beenden: Beide Sitzungen verlieren sie sofort (sandbox-ai bridge revoke)'},
    'Lift the suspension of the selected bridge once its cause (a kill switch, a canary alarm) is gone (sandbox-ai bridge resume)': {
        'en': 'Lift the suspension of the selected bridge once its cause (a kill switch, a canary alarm) is gone (sandbox-ai bridge resume)',
        'de': 'Die Aussetzung der gewählten Brücke aufheben, sobald ihr Grund (ein Kill-Switch, ein Canary-Alarm) weg ist (sandbox-ai bridge resume)'},
    'The bridges could not be read: {error}': {
        'en': 'The bridges could not be read: {error}',
        'de': 'Die Brücken konnten nicht gelesen werden: {error}'},
    'Only a suspended bridge is resumed.': {
        'en': 'Only a suspended bridge is resumed.',
        'de': 'Nur eine ausgesetzte Brücke wird fortgesetzt.'},
    'Not bridged': {
        'en': 'Not bridged',
        'de': 'Nicht verbunden'},
    'Create this bridge?': {
        'en': 'Create this bridge?',
        'de': 'Diese Brücke anlegen?'},
    'Create bridge': {
        'en': 'Create bridge',
        'de': 'Brücke anlegen'},
    'Revoke bridge {id} between {a} and {b}? Both lose it at once.': {
        'en': 'Revoke bridge {id} between {a} and {b}? Both lose it at once.',
        'de': 'Brücke {id} zwischen {a} und {b} zurücknehmen? Beide verlieren sie sofort.'},
    'Resume bridge {id} between {a} and {b}? They reach each other again as it allows.': {
        'en': 'Resume bridge {id} between {a} and {b}? They reach each other again as it allows.',
        'de': 'Brücke {id} zwischen {a} und {b} fortsetzen? Sie erreichen einander wieder, wie sie es erlaubt.'},
    '{name} runs {agent}, which reads its MCP servers only when it starts: its relay opens now, but its agent does not see the bridge (a restart does not keep a bridge).': {
        'en': '{name} runs {agent}, which reads its MCP servers only when it starts: its relay opens now, but its agent does not see the bridge (a restart does not keep a bridge).',
        'de': '{name} führt {agent} aus, das seine MCP-Server nur beim Start liest: Sein Relay öffnet sich jetzt, aber sein Agent sieht die Brücke nicht (ein Neustart behält keine Brücke).'},
    '{state}, {bridged}': {
        'en': '{state}, {bridged}',
        'de': '{state}, {bridged}'},
    # == --show-thinking of the agents of 0.1.97 (thinking.SWITCHES, thinking.NO_SWITCH) ==
    "OpenCode 2's thinking display in its cli.json (as Expand/Collapse thinking in its palette switches it)": {
        'en': "OpenCode 2's thinking display in its cli.json (as Expand/Collapse thinking in its palette switches it)",
        'de': 'Die Anzeige des Denkprozesses von OpenCode 2 in seiner cli.json (wie Expand/Collapse thinking in seiner Befehlspalette sie umschaltet)'},
    "Pi's setting hideThinkingBlock": {
        'en': "Pi's setting hideThinkingBlock",
        'de': 'Die Einstellung hideThinkingBlock von Pi'},
    "nanobot's showReasoning (its terminal client, CLI and WebUI)": {
        'en': "nanobot's showReasoning (its terminal client, CLI and WebUI)",
        'de': 'showReasoning von nanobot (sein Terminal-Client, seine CLI und seine WebUI)'},
    "OpenHands has no setting for it: each message's thinking is folded (Thinking), a click unfolds it": {
        'en': "OpenHands has no setting for it: each message's thinking is folded (Thinking), a click unfolds it",
        'de': 'OpenHands hat dafür keine Einstellung: Der Denkprozess jeder Nachricht ist eingeklappt (Thinking), '
              'ein Klick klappt ihn auf'},
    'Letta Code has no setting for it: its thinking is folded in the terminal, Ctrl+T unfolds it in the session': {
        'en': 'Letta Code has no setting for it: its thinking is folded in the terminal, Ctrl+T unfolds it in the session',
        'de': 'Letta Code hat dafür keine Einstellung: Sein Denkprozess ist im Terminal eingeklappt, Strg+T klappt '
              'ihn in der Sitzung auf'},
    # == tabs of ended starts (terminal._ended, ui.sync_tabs) ==
    '{title} (failed)': {
        'en': '{title} (failed)',
        'de': '{title} (fehlgeschlagen)'},
    '{title} (detached)': {
        'en': '{title} (detached)',
        'de': '{title} (getrennt)'},
    # == Terminals: why a kept tab was not reopened (terminal.reopen_listed) ==
    'Not reopened (paused: resume it first): {names}': {
        'en': 'Not reopened (paused: resume it first): {names}',
        'de': 'Nicht wieder geöffnet (pausiert: zuerst fortsetzen): {names}'},
    'Not reopened (it runs without a terminal: see its log in Sessions): {names}': {
        'en': 'Not reopened (it runs without a terminal: see its log in Sessions): {names}',
        'de': 'Nicht wieder geöffnet (läuft ohne Terminal: siehe sein Protokoll unter Sitzungen): {names}'},
    'Not reopened (its agent ended, its sandbox runs on: see Sessions): {names}': {
        'en': 'Not reopened (its agent ended, its sandbox runs on: see Sessions): {names}',
        'de': 'Nicht wieder geöffnet (sein Agent ist beendet, seine Sandbox läuft weiter: siehe Sitzungen): {names}'},
    'Not reopened (no terminal yet: attach it from Sessions once it has started): {names}': {
        'en': 'Not reopened (no terminal yet: attach it from Sessions once it has started): {names}',
        'de': 'Nicht wieder geöffnet (noch kein Terminal: verbinden Sie sich unter Sitzungen, sobald es gestartet ist): {names}'},
    'Not reopened (nothing to attach to): {names}': {
        'en': 'Not reopened (nothing to attach to): {names}',
        'de': 'Nicht wieder geöffnet (nichts zum Verbinden): {names}'},
    'Waiting for the terminal of {names} (it still starts): its tab opens once it is there.': {
        'en': 'Waiting for the terminal of {names} (it still starts): its tab opens once it is there.',
        'de': 'Es wird auf das Terminal von {names} gewartet (es startet noch): sein Tab öffnet sich, sobald es da ist.'},
    # == a session whose tmux session has ended (sessions.terminal_state "ended") ==
    'no agent: its tmux session ended (see log)': {
        'en': 'no agent: its tmux session ended (see log)',
        'de': 'kein Agent: seine tmux-Sitzung ist beendet (siehe Protokoll)'},
    'Its tmux session has ended - the agent and its shell window - but its sandbox has not: there is no agent to attach to any more. Stop it, then Resume continues it. The end of its log:': {
        'en': 'Its tmux session has ended - the agent and its shell window - but its sandbox has not: there is no agent to attach to any more. Stop it, then Resume continues it. The end of its log:',
        'de': 'Seine tmux-Sitzung ist beendet - der Agent und sein Shell-Fenster -, seine Sandbox aber nicht: Es gibt keinen Agenten mehr zum Verbinden. Stoppen Sie sie, dann setzt Fortsetzen sie fort. Das Ende ihres Protokolls:'},
    'No agent any more: its tmux session has ended (the agent and its shell window), its sandbox has not. Stop it, then resume it.': {
        'en': 'No agent any more: its tmux session has ended (the agent and its shell window), its sandbox has not. Stop it, then resume it.',
        'de': 'Kein Agent mehr: Seine tmux-Sitzung ist beendet (der Agent und sein Shell-Fenster), seine Sandbox nicht. Stoppen Sie sie, dann setzen Sie sie fort.'},
    '{kind} {name}: {what}': {
        'en': '{kind} {name}: {what}',
        'de': '{kind} {name}: {what}'},
    'Take these updates now: {list}?': {
        'en': 'Take these updates now: {list}?',
        'de': 'Diese Updates jetzt nehmen: {list}?'},
    'Each image listed is built again (it takes a while); a session that runs keeps its image until it is restarted.': {
        'en': 'Each image listed is built again (it takes a while); a session that runs keeps its image until it is restarted.',
        'de': 'Jedes aufgeführte Image wird neu gebaut (das dauert eine Weile); eine laufende Sitzung behält ihr Image, bis sie neu gestartet wird.'},
    'Take everything listed now: MCP servers, toolchains, the Burp jar, and each image built again (sandbox-ai outdated --update)': {
        'en': 'Take everything listed now: MCP servers, toolchains, the Burp jar, and each image built again (sandbox-ai outdated --update)',
        'de': 'Alles Aufgeführte jetzt nehmen: MCP-Server, Toolchains, das Burp-Jar, und jedes Image neu bauen (sandbox-ai outdated --update)'},
    'Built again: {list}': {
        'en': 'Built again: {list}',
        'de': 'Neu gebaut: {list}'},
    'Still on their older image until restarted: {list}': {
        'en': 'Still on their older image until restarted: {list}',
        'de': 'Bis zum Neustart noch auf ihrem älteren Image: {list}'},
    'On their older image until they end: {list}': {
        'en': 'On their older image until they end: {list}',
        'de': 'Auf ihrem älteren Image, bis sie enden: {list}'},
    '{instances} run {runs}, the definition names {defined}': {
        'en': '{instances} run {runs}, the definition names {defined}',
        'de': '{instances} laufen mit {runs}, die Definition nennt {defined}'},
    "the jar written for your Burp is of {written}, the server's image now {source}": {
        'en': "the jar written for your Burp is of {written}, the server's image now {source}",
        'de': 'das für Ihr Burp geschriebene Jar stammt aus {written}, das Image des Servers ist jetzt {source}'},
    '{version} rebuilt in the catalog': {
        'en': '{version} rebuilt in the catalog',
        'de': '{version} im Katalog neu gebaut'},
    "built from other files of sandbox-ai than this version's (its base, pinned tools or guards changed)": {
        'en': "built from other files of sandbox-ai than this version's (its base, pinned tools or guards changed)",
        'de': 'aus anderen Dateien von sandbox-ai gebaut als denen dieser Version (Basis, festgelegte Werkzeuge oder Schutzmechanismen geändert)'},
    'its base image was rebuilt since': {
        'en': 'its base image was rebuilt since',
        'de': 'sein Basis-Image wurde seitdem neu gebaut'},
    'its extension changed since it was built': {
        'en': 'its extension changed since it was built',
        'de': 'seine Erweiterung hat sich seit dem Bau geändert'},
    "built from other files than this version's (ARTEX's security patches or its pinned build changed): --artex refuses it until it is built again": {
        'en': "built from other files than this version's (ARTEX's security patches or its pinned build changed): --artex refuses it until it is built again",
        'de': "aus anderen Dateien gebaut als denen dieser Version (ARTEX' Sicherheits-Patches oder sein festgelegter Build geändert): --artex lehnt es ab, bis es neu gebaut ist"},
    '(UNSIGNED catalog)': {
        'en': '(UNSIGNED catalog)',
        'de': '(UNSIGNIERTER Katalog)'},
}
