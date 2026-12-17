"""English and German texts of the app, part 10 of 13 (i18n.TEXTS: every entry has both). Export… and Import… of a board or session (bundle_dialogs.py; sandbox-ai board e...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == Export… and Import… of a board or session (bundle_dialogs.py; sandbox-ai board export|import) ==
    'Write this board as one file another machine imports: its start, its MCP and LLM servers, rulesets, kits, presets and image recipes - folders as placeholders, secrets by name only': {
        'en': 'Write this board as one file another machine imports: its start, its MCP and LLM servers, rulesets, kits, presets and image recipes - folders as placeholders, secrets by name only',
        'de': 'Dieses Board als eine Datei schreiben, die ein anderer Rechner importiert: sein Start, seine MCP- und LLM-Server, Regelwerke, Kits, Vorlagen und Image-Rezepte - Ordner als Platzhalter, Geheimnisse nur mit Namen'},
    "Take a board's or session's file in: its plan first (what is created, reused, missing), then, confirmed, its parts written and the board shown here": {
        'en': "Take a board's or session's file in: its plan first (what is created, reused, missing), then, confirmed, its parts written and the board shown here",
        'de': 'Die Datei eines Boards oder einer Sitzung übernehmen: zuerst ihr Plan (was angelegt, wiederverwendet wird, was fehlt), dann, bestätigt, ihre Teile geschrieben und das Board hier gezeigt'},
    'Imported board {name}: check it, then Start (it was not started).': {
        'en': 'Imported board {name}: check it, then Start (it was not started).',
        'de': 'Importiertes Board {name}: prüfen Sie es, dann Starten (es wurde nicht gestartet).'},
    'Export': {
        'en': 'Export',
        'de': 'Exportieren'},
    'This sandbox-ai cannot export a board yet ({command}): update it.': {
        'en': 'This sandbox-ai cannot export a board yet ({command}): update it.',
        'de': 'Dieses sandbox-ai kann noch kein Board exportieren ({command}): aktualisieren Sie es.'},
    'Import a board': {
        'en': 'Import a board',
        'de': 'Board importieren'},
    'This sandbox-ai cannot import a board yet ({command}): update it.': {
        'en': 'This sandbox-ai cannot import a board yet ({command}): update it.',
        'de': 'Dieses sandbox-ai kann noch kein Board importieren ({command}): aktualisieren Sie es.'},
    'Imported on {host}: choose that host to see the board.': {
        'en': 'Imported on {host}: choose that host to see the board.',
        'de': 'Auf {host} importiert: wählen Sie diesen Host, um das Board zu sehen.'},
    'The imported board cannot be shown: {error}': {
        'en': 'The imported board cannot be shown: {error}',
        'de': 'Das importierte Board kann nicht gezeigt werden: {error}'},
    'Board {name} from {kind} {source} (sandbox-ai {version})': {
        'en': 'Board {name} from {kind} {source} (sandbox-ai {version})',
        'de': 'Board {name} aus {kind} {source} (sandbox-ai {version})'},
    'Export {name}': {
        'en': 'Export {name}',
        'de': '{name} exportieren'},
    'Bundle file': {
        'en': 'Bundle file',
        'de': 'Paketdatei'},
    'Choose where the bundle is written': {
        'en': 'Choose where the bundle is written',
        'de': 'Wählen, wohin das Paket geschrieben wird'},
    'Include images': {
        'en': 'Include images',
        'de': 'Images einschließen'},
    'Bundles (*.json *.tar)': {
        'en': 'Bundles (*.json *.tar)',
        'de': 'Pakete (*.json *.tar)'},
    'Exporting… (with images this can take minutes)': {
        'en': 'Exporting… (with images this can take minutes)',
        'de': 'Wird exportiert… (mit Images kann das Minuten dauern)'},
    'Exported.': {
        'en': 'Exported.',
        'de': 'Exportiert.'},
    'Choose the bundle': {
        'en': 'Choose the bundle',
        'de': 'Das Paket wählen'},
    "Board's name": {
        'en': "Board's name",
        'de': 'Name des Boards'},
    'the name in the bundle': {
        'en': 'the name in the bundle',
        'de': 'der Name im Paket'},
    'Load its images': {
        'en': 'Load its images',
        'de': 'Seine Images laden'},
    'Replace the parts of the same name here': {
        'en': 'Replace the parts of the same name here',
        'de': 'Gleichnamige Teile hier ersetzen'},
    'Folders and values of the bundle': {
        'en': 'Folders and values of the bundle',
        'de': 'Ordner und Werte des Pakets'},
    'Choose a bundle, then Check.': {
        'en': 'Choose a bundle, then Check.',
        'de': 'Wählen Sie ein Paket, dann Prüfen.'},
    "The import's plan": {
        'en': "The import's plan",
        'de': 'Der Plan des Imports'},
    'Import the board of {path}: write its parts here (MCP and LLM servers, kits, presets, rulesets, image recipes) and keep the board? It is not started.': {
        'en': 'Import the board of {path}: write its parts here (MCP and LLM servers, kits, presets, rulesets, image recipes) and keep the board? It is not started.',
        'de': 'Das Board aus {path} importieren: seine Teile hier schreiben (MCP- und LLM-Server, Kits, Vorlagen, Regelwerke, Image-Rezepte) und das Board behalten? Es wird nicht gestartet.'},
    'Folder {marker}: {path}': {
        'en': 'Folder {marker}: {path}',
        'de': 'Ordner {marker}: {path}'},
    'Reused (the same is here)': {
        'en': 'Reused (the same is here)',
        'de': 'Wiederverwendet (dasselbe ist hier)'},
    'Replaced': {
        'en': 'Replaced',
        'de': 'Ersetzt'},
    'Not in the bundle: {what}': {
        'en': 'Not in the bundle: {what}',
        'de': 'Nicht im Paket: {what}'},
    'Note: {text}': {
        'en': 'Note: {text}',
        'de': 'Hinweis: {text}'},
    'Warning: {text}': {
        'en': 'Warning: {text}',
        'de': 'Warnung: {text}'},
    'Starts as: {command}': {
        'en': 'Starts as: {command}',
        'de': 'Startet als: {command}'},
    'Problems:': {
        'en': 'Problems:',
        'de': 'Probleme:'},
    'One file with everything its start needs that exists only here: its options, the board, the MCP and LLM servers, rulesets, kits, presets and image recipes it uses. Folders become placeholders that the import asks for (their contents are not in it).': {
        'en': 'One file with everything its start needs that exists only here: its options, the board, the MCP and LLM servers, rulesets, kits, presets and image recipes it uses. Folders become placeholders that the import asks for (their contents are not in it).',
        'de': 'Eine Datei mit allem, was sein Start braucht und nur hier existiert: seine Optionen, das Board, die MCP- und LLM-Server, Regelwerke, Kits, Vorlagen und Image-Rezepte, die er nutzt. Ordner werden Platzhalter, beim Import erfragt (ihr Inhalt ist nicht enthalten).'},
    'Where the bundle is written (a file of this machine)': {
        'en': 'Where the bundle is written (a file of this machine)',
        'de': 'Wohin das Paket geschrieben wird (eine Datei dieses Rechners)'},
    "Also the images of its MCP servers and services (podman save): the bundle works offline, as a tar archive - a much larger file. The agents' own images never: they are built on each machine (--images)": {
        'en': "Also the images of its MCP servers and services (podman save): the bundle works offline, as a tar archive - a much larger file. The agents' own images never: they are built on each machine (--images)",
        'de': 'Auch die Images seiner MCP-Server und Services (podman save): das Paket funktioniert offline, als tar-Archiv - eine viel größere Datei. Die eigenen Images der Agenten nie: sie werden auf jedem Rechner gebaut (--images)'},
    'Write the bundle ({command})': {
        'en': 'Write the bundle ({command})',
        'de': 'Das Paket schreiben ({command})'},
    'Choose where the bundle is written.': {
        'en': 'Choose where the bundle is written.',
        'de': 'Wählen Sie, wohin das Paket geschrieben wird.'},
    'Not exported (exit {status}): see what sandbox-ai said below.': {
        'en': 'Not exported (exit {status}): see what sandbox-ai said below.',
        'de': 'Nicht exportiert (Exit {status}): siehe unten, was sandbox-ai sagte.'},
    'A bundle from elsewhere is passed on, not yours: what a passed-on preset may not carry is refused, and nothing is written before you see its plan and confirm it. The board is not started.': {
        'en': 'A bundle from elsewhere is passed on, not yours: what a passed-on preset may not carry is refused, and nothing is written before you see its plan and confirm it. The board is not started.',
        'de': 'Ein Paket von anderswo ist weitergegeben, nicht Ihres: was eine weitergegebene Vorlage nicht enthalten darf, wird abgelehnt, und nichts wird geschrieben, bevor Sie seinen Plan sehen und bestätigen. Das Board wird nicht gestartet.'},
    "The board's name here (--as; lower-case letters, digits, _ and -)": {
        'en': "The board's name here (--as; lower-case letters, digits, _ and -)",
        'de': 'Der Name des Boards hier (--as; Kleinbuchstaben, Ziffern, _ und -)'},
    'Load the images the bundle carries into Podman here, each archive checked first (--images)': {
        'en': 'Load the images the bundle carries into Podman here, each archive checked first (--images)',
        'de': 'Die Images des Pakets hier in Podman laden, jedes Archiv zuerst geprüft (--images)'},
    "A part of that name here that is defined otherwise (an MCP or LLM server, a kit, a preset, the board) is replaced by the bundle's (--replace, asked first); without, the import is refused": {
        'en': "A part of that name here that is defined otherwise (an MCP or LLM server, a kit, a preset, the board) is replaced by the bundle's (--replace, asked first); without, the import is refused",
        'de': 'Ein gleichnamiges Teil hier, das anders definiert ist (ein MCP- oder LLM-Server, ein Kit, eine Vorlage, das Board), wird durch das des Pakets ersetzt (--replace, vorher gefragt); ohne wird der Import abgelehnt'},
    "Show the import's plan: nothing is written (--check)": {
        'en': "Show the import's plan: nothing is written (--check)",
        'de': 'Den Plan des Imports zeigen: nichts wird geschrieben (--check)'},
    'Write its parts and keep the board, after asking ({command})': {
        'en': 'Write its parts and keep the board, after asking ({command})',
        'de': 'Seine Teile schreiben und das Board behalten, nach Rückfrage ({command})'},
    'Choose the bundle.': {
        'en': 'Choose the bundle.',
        'de': 'Wählen Sie das Paket.'},
    'Done: imported as {name}.': {
        'en': 'Done: imported as {name}.',
        'de': 'Fertig: importiert als {name}.'},
    'Importing…': {
        'en': 'Importing…',
        'de': 'Wird importiert…'},
    'It failed: {error}': {
        'en': 'It failed: {error}',
        'de': 'Fehlgeschlagen: {error}'},
    'Imported as {name}: shown on the Board page (not started).': {
        'en': 'Imported as {name}: shown on the Board page (not started).',
        'de': 'Importiert als {name}: auf der Board-Seite gezeigt (nicht gestartet).'},
    'Folder {marker}': {
        'en': 'Folder {marker}',
        'de': 'Ordner {marker}'},
    'Value {marker}': {
        'en': 'Value {marker}',
        'de': 'Wert {marker}'},
    "That is a folder: give a file's name.": {
        'en': "That is a folder: give a file's name.",
        'de': 'Das ist ein Ordner: geben Sie den Namen einer Datei an.'},
    '{path} exists. Replace it with the bundle?': {
        'en': '{path} exists. Replace it with the bundle?',
        'de': '{path} existiert. Durch das Paket ersetzen?'},
    'Secrets named (never their values): {names}': {
        'en': 'Secrets named (never their values): {names}',
        'de': 'Genannte Geheimnisse (nie ihre Werte): {names}'},
    'Not in it: {what}': {
        'en': 'Not in it: {what}',
        'de': 'Nicht enthalten: {what}'},
    'Folders the import asks for: {count}': {
        'en': 'Folders the import asks for: {count}',
        'de': 'Ordner, nach denen der Import fragt: {count}'},
    'It is imported on {host}.': {
        'en': 'It is imported on {host}.',
        'de': 'Es wird auf {host} importiert.'},
    'Check first: Import follows its plan.': {
        'en': 'Check first: Import follows its plan.',
        'de': 'Prüfen Sie zuerst: Importieren folgt seinem Plan.'},
    'Replaced: {names}': {
        'en': 'Replaced: {names}',
        'de': 'Ersetzt: {names}'},
    'Not importable as it is: resolve what is listed under Problems (a folder, a value, a name), then Check again.': {
        'en': 'Not importable as it is: resolve what is listed under Problems (a folder, a value, a name), then Check again.',
        'de': 'So nicht importierbar: Klären Sie, was unter Probleme steht (ein Ordner, ein Wert, ein Name), und wählen Sie dann erneut Prüfen.'},
    'It can be imported: Import writes what is listed.': {
        'en': 'It can be imported: Import writes what is listed.',
        'de': 'Es kann importiert werden: Importieren schreibt, was aufgeführt ist.'},
    "{label}: the folder here (the bundle's: {path})": {
        'en': "{label}: the folder here (the bundle's: {path})",
        'de': '{label}: der Ordner hier (der des Pakets: {path})'},
    'Withheld from the bundle (it looked like a secret): {label}': {
        'en': 'Withheld from the bundle (it looked like a secret): {label}',
        'de': 'Im Paket zurückgehalten (sah wie ein Geheimnis aus): {label}'},
    'Missing here ({kind}): {name} - {fix}': {
        'en': 'Missing here ({kind}): {name} - {fix}',
        'de': 'Fehlt hier ({kind}): {name} - {fix}'},
    '{text} (fix: {fix})': {
        'en': '{text} (fix: {fix})',
        'de': '{text} (Abhilfe: {fix})'},
    'Export the session': {
        'en': 'Export the session',
        'de': 'Die Sitzung exportieren'},
    'Only for sessions: a run without a kept start has no configuration to export.': {
        'en': 'Only for sessions: a run without a kept start has no configuration to export.',
        'de': 'Nur für Sitzungen: ein Lauf ohne aufbewahrten Start hat keine Konfiguration zum Exportieren.'},
    'This sandbox-ai cannot export a session yet ({command}): update it.': {
        'en': 'This sandbox-ai cannot export a session yet ({command}): update it.',
        'de': 'Dieses sandbox-ai kann noch keine Sitzung exportieren ({command}): aktualisieren Sie es.'},
    'Write the selected session as one file another machine imports: its options, MCP and LLM servers, rulesets, kits, presets and image recipes - folders as placeholders, secrets by name only ({command})': {
        'en': 'Write the selected session as one file another machine imports: its options, MCP and LLM servers, rulesets, kits, presets and image recipes - folders as placeholders, secrets by name only ({command})',
        'de': 'Die gewählte Sitzung als eine Datei schreiben, die ein anderer Rechner importiert: ihre Optionen, MCP- und LLM-Server, Regelwerke, Kits, Vorlagen und Image-Rezepte - Ordner als Platzhalter, Geheimnisse nur mit Namen ({command})'},
    "The file holds this machine's folder paths and names (servers, hosts, the session's): pass it on knowingly. Never in it: a secret's value, a token, a login, the agent's login files, cookies or a HOME's contents - secrets and logins are named only, to give where it is imported.": {
        'en': "The file holds this machine's folder paths and names (servers, hosts, the session's): pass it on knowingly. Never in it: a secret's value, a token, a login, the agent's login files, cookies or a HOME's contents - secrets and logins are named only, to give where it is imported.",
        'de': 'Die Datei enthält die Ordnerpfade und Namen dieses Rechners (Server, Hosts, die der Sitzung): geben Sie sie bewusst weiter. Nie darin: der Wert eines Geheimnisses, ein Token, eine Anmeldung, die Anmeldedateien des Agenten, Cookies oder der Inhalt eines HOME - Geheimnisse und Anmeldungen werden nur genannt, um sie dort anzugeben, wo importiert wird.'},
    'Take MCP servers of an unsigned catalog': {
        'en': 'Take MCP servers of an unsigned catalog',
        'de': 'MCP-Server eines nicht signierten Katalogs übernehmen'},
    'An MCP server the bundle names from a catalog whose signature is not checked is refused unless chosen here (--unsigned, as sandbox-ai mcp import takes it)': {
        'en': 'An MCP server the bundle names from a catalog whose signature is not checked is refused unless chosen here (--unsigned, as sandbox-ai mcp import takes it)',
        'de': 'Ein MCP-Server, den das Paket aus einem Katalog nennt, dessen Signatur nicht geprüft wird, wird abgelehnt, außer er wird hier gewählt (--unsigned, wie sandbox-ai mcp import es nimmt)'},
    'On ntfy.sh whoever knows the topic reads its messages: take a long random one, or a server of your own with a token.': {
        'en': 'On ntfy.sh whoever knows the topic reads its messages: take a long random one, or a server of your own with a token.',
        'de': 'Auf ntfy.sh liest jeder, der das Topic kennt, seine Nachrichten: nehmen Sie ein langes zufälliges oder einen eigenen Server mit Token.'},
    'Create a bot with @BotFather, keep its token as a secret, send the bot a message; your chat ID: @userinfobot. Sent as plain text.': {
        'en': 'Create a bot with @BotFather, keep its token as a secret, send the bot a message; your chat ID: @userinfobot. Sent as plain text.',
        'de': 'Legen Sie einen Bot bei @BotFather an, speichern Sie sein Token als Geheimnis, schicken Sie dem Bot eine Nachricht; Ihre Chat-ID: @userinfobot. Gesendet als reiner Text.'},
    'WhatsApp Business Cloud API: a business may start a conversation only with an approved template whose body has one variable. Without a template, plain text arrives only within 24 hours after the recipient last wrote to that number.': {
        'en': 'WhatsApp Business Cloud API: a business may start a conversation only with an approved template whose body has one variable. Without a template, plain text arrives only within 24 hours after the recipient last wrote to that number.',
        'de': 'WhatsApp Business Cloud API: Ein Unternehmen darf ein Gespräch nur mit einer genehmigten Vorlage beginnen, deren Text eine Variable hat. Ohne Vorlage kommt reiner Text nur innerhalb von 24 Stunden nach der letzten Nachricht des Empfängers an diese Nummer an.'},
    'An HTTPS POST of JSON. A URL that carries its key (Slack, Discord): keep it as a secret.': {
        'en': 'An HTTPS POST of JSON. A URL that carries its key (Slack, Discord): keep it as a secret.',
        'de': 'Ein HTTPS-POST mit JSON. Eine URL, die ihren Schlüssel trägt (Slack, Discord): Speichern Sie sie als Geheimnis.'},
    'Alarms (always, also in quiet hours)': {
        'en': 'Alarms (always, also in quiet hours)',
        'de': 'Alarme (immer, auch in Ruhezeiten)'},
    'Limits reached': {
        'en': 'Limits reached',
        'de': 'Limits erreicht'},
    'Run ended': {
        'en': 'Run ended',
        'de': 'Lauf beendet'},
    'Run failed': {
        'en': 'Run failed',
        'de': 'Lauf fehlgeschlagen'},
    'away: while neither the app nor the web interface watches': {
        'en': 'away: while neither the app nor the web interface watches',
        'de': 'away: solange weder die App noch die Weboberfläche beobachtet'},
    'Saved: {name}': {
        'en': 'Saved: {name}',
        'de': 'Gespeichert: {name}'},
    'Removed: {name}': {
        'en': 'Removed: {name}',
        'de': 'Entfernt: {name}'},
    'Topic': {
        'en': 'Topic',
        'de': 'Topic'},
    "Token (a secret's name, optional)": {
        'en': "Token (a secret's name, optional)",
        'de': 'Token (Name eines Geheimnisses, optional)'},
    "Bot token (a secret's name)": {
        'en': "Bot token (a secret's name)",
        'de': 'Bot-Token (Name eines Geheimnisses)'},
    'Chat ID': {
        'en': 'Chat ID',
        'de': 'Chat-ID'},
    'Another API URL (optional)': {
        'en': 'Another API URL (optional)',
        'de': 'Andere API-URL (optional)'},
    'Phone-number ID': {
        'en': 'Phone-number ID',
        'de': 'Telefonnummer-ID'},
    "Access token (a secret's name)": {
        'en': "Access token (a secret's name)",
        'de': 'Zugriffstoken (Name eines Geheimnisses)'},
    'Recipient': {
        'en': 'Recipient',
        'de': 'Empfänger'},
    'Approved template (optional)': {
        'en': 'Approved template (optional)',
        'de': 'Genehmigte Vorlage (optional)'},
    'Its language': {
        'en': 'Its language',
        'de': 'Ihre Sprache'},
    'URL secret (instead of the URL)': {
        'en': 'URL secret (instead of the URL)',
        'de': 'URL-Geheimnis (statt der URL)'},
    'Events': {
        'en': 'Events',
        'de': 'Ereignisse'},
    'When': {
        'en': 'When',
        'de': 'Wann'},
    'A message says': {
        'en': 'A message says',
        'de': 'Eine Nachricht sagt'},
    'Quiet hours (alarms still go)': {
        'en': 'Quiet hours (alarms still go)',
        'de': 'Ruhezeiten (Alarme gehen trotzdem)'},
    'At most one message per': {
        'en': 'At most one message per',
        'de': 'Höchstens eine Nachricht je'},
    'Phone channels': {
        'en': 'Phone channels',
        'de': 'Telefon-Kanäle'},
    'sandbox-ai notify test: send a test message now and say how it went': {
        'en': 'sandbox-ai notify test: send a test message now and say how it went',
        'de': 'sandbox-ai notify test: jetzt eine Testnachricht senden und melden, wie es lief'},
    'Link in the messages': {
        'en': 'Link in the messages',
        'de': 'Link in den Nachrichten'},
    'Save link': {
        'en': 'Save link',
        'de': 'Link speichern'},
    'Sending a test message on {name}…': {
        'en': 'Sending a test message on {name}…',
        'de': 'Testnachricht über {name} wird gesendet…'},
    'Link saved': {
        'en': 'Link saved',
        'de': 'Link gespeichert'},
    'No link in the messages': {
        'en': 'No link in the messages',
        'de': 'Kein Link in den Nachrichten'},
    'Edit phone channel': {
        'en': 'Edit phone channel',
        'de': 'Telefon-Kanal bearbeiten'},
    'Add phone channel': {
        'en': 'Add phone channel',
        'de': 'Telefon-Kanal hinzufügen'},
    'minimal: only that something waits': {
        'en': 'minimal: only that something waits',
        'de': 'minimal: nur, dass etwas wartet'},
    'normal: kind, run, what, time': {
        'en': 'normal: kind, run, what, time',
        'de': 'normal: Art, Lauf, Was, Uhrzeit'},
    'full: also destinations and paths': {
        'en': 'full: also destinations and paths',
        'de': 'full: auch Ziele und Pfade'},
    'Sends to': {
        'en': 'Sends to',
        'de': 'Sendet an'},
    'When, detail': {
        'en': 'When, detail',
        'de': 'Wann, Detail'},
    'Last message': {
        'en': 'Last message',
        'de': 'Letzte Nachricht'},
    'This sandbox-ai has no phone notifications yet; update it.': {
        'en': 'This sandbox-ai has no phone notifications yet; update it.',
        'de': 'Dieses sandbox-ai hat noch keine Benachrichtigungen aufs Telefon; aktualisieren Sie es.'},
    'The sandbox-ai of {host} has no phone notifications yet; update it (Hosts page).': {
        'en': 'The sandbox-ai of {host} has no phone notifications yet; update it (Hosts page).',
        'de': 'Das sandbox-ai von {host} hat noch keine Benachrichtigungen aufs Telefon; aktualisieren Sie es '
              '(Seite Hosts).'},
    'The sandbox-ai of {host} has no schedules yet; update it (Hosts page).': {
        'en': 'The sandbox-ai of {host} has no schedules yet; update it (Hosts page).',
        'de': 'Das sandbox-ai von {host} hat noch keine Zeitpläne; aktualisieren Sie es (Seite Hosts).'},
    'Cannot list the phone channels: {error}': {
        'en': 'Cannot list the phone channels: {error}',
        'de': 'Die Telefon-Kanäle lassen sich nicht auflisten: {error}'},
    '{count} phone channels on {host}. The messages go out from that host, never from inside a sandbox; tokens are the names of its secrets.': {
        'en': '{count} phone channels on {host}. The messages go out from that host, never from inside a sandbox; tokens are the names of its secrets.',
        'de': '{count} Telefon-Kanäle auf {host}. Die Nachrichten gehen von diesem Host aus, nie aus einer Sandbox heraus; Tokens sind die Namen seiner Geheimnisse.'},
    'No phone channels on {host}. Add one: questions and alarms reach your phone while you are away.': {
        'en': 'No phone channels on {host}. Add one: questions and alarms reach your phone while you are away.',
        'de': 'Keine Telefon-Kanäle auf {host}. Fügen Sie einen hinzu: Fragen und Alarme erreichen Ihr Telefon, wenn Sie nicht da sind.'},
    'Phone notifications': {
        'en': 'Phone notifications',
        'de': 'Benachrichtigungen aufs Telefon'},
    'Sent: {name}': {
        'en': 'Sent: {name}',
        'de': 'Gesendet: {name}'},
    'Not sent: {name}: {error}': {
        'en': 'Not sent: {name}: {error}',
        'de': 'Nicht gesendet: {name}: {error}'},
    'Not done.': {
        'en': 'Not done.',
        'de': 'Nicht erledigt.'},
    'sent': {
        'en': 'sent',
        'de': 'gesendet'},
    'failed: {error}': {
        'en': 'failed: {error}',
        'de': 'fehlgeschlagen: {error}'},
    "Send the questions and alarms of this host to {name} ({kind})? The service receives what the detail allows: the kind, the run's name, a short what, and with full also destinations and paths.": {
        'en': "Send the questions and alarms of this host to {name} ({kind})? The service receives what the detail allows: the kind, the run's name, a short what, and with full also destinations and paths.",
        'de': 'Die Fragen und Alarme dieses Hosts an {name} ({kind}) senden? Der Dienst erhält, was die Detailstufe erlaubt: die Art, den Namen des Laufs, ein kurzes Was und mit full auch Ziele und Pfade.'},
    'Remove the phone channel {name}? Its questions and alarms no longer reach you there.': {
        'en': 'Remove the phone channel {name}? Its questions and alarms no longer reach you there.',
        'de': 'Den Telefon-Kanal {name} entfernen? Seine Fragen und Alarme erreichen Sie dort nicht mehr.'},
    'quiet {hours}': {
        'en': 'quiet {hours}',
        'de': 'Ruhe {hours}'},
    'Questions and alarms to your phone while you are away (sandbox-ai notify): ntfy, Telegram, WhatsApp or a webhook. Sent by the host the sandboxes run on - never from inside a sandbox - with the tokens as the names of its secrets.': {
        'en': 'Questions and alarms to your phone while you are away (sandbox-ai notify): ntfy, Telegram, WhatsApp or a webhook. Sent by the host the sandboxes run on - never from inside a sandbox - with the tokens as the names of its secrets.',
        'de': 'Fragen und Alarme aufs Telefon, wenn Sie nicht da sind (sandbox-ai notify): ntfy, Telegram, WhatsApp oder ein Webhook. Gesendet vom Host, auf dem die Sandboxen laufen - nie aus einer Sandbox heraus -, mit den Tokens als Namen seiner Geheimnisse.'},
    # scheduled runs (sandbox-ai schedule): the Sessions page's Schedules
    "(the board's)": {
        'en': "(the board's)",
        'de': '(der des Boards)'},
    'A new schedule: when, the agent with its task and options, what happens to its questions (sandbox-ai schedule add)': {
        'en': 'A new schedule: when, the agent with its task and options, what happens to its questions (sandbox-ai schedule add)',
        'de': 'Ein neuer Zeitplan: wann, der Agent mit seiner Aufgabe und seinen Optionen, was mit seinen Fragen geschieht (sandbox-ai schedule add)'},
    'Add schedule': {
        'en': 'Add schedule',
        'de': 'Zeitplan hinzufügen'},
    'Agent arguments (its one-shot form, without a task)': {
        'en': 'Agent arguments (its one-shot form, without a task)',
        'de': 'Agent-Argumente (seine Einmal-Form, ohne Aufgabe)'},
    'Also run on each push to this repository (a path on that host)': {
        'en': 'Also run on each push to this repository (a path on that host)',
        'de': 'Auch bei jedem Push in dieses Repository ausführen (ein Pfad auf diesem Host)'},
    'Board (kept on that host)': {
        'en': 'Board (kept on that host)',
        'de': 'Board (auf diesem Host aufbewahrt)'},
    'Cannot list the schedules: {error}': {
        'en': 'Cannot list the schedules: {error}',
        'de': 'Die Zeitpläne lassen sich nicht auflisten: {error}'},
    'Cannot read the history: {error}': {
        'en': 'Cannot read the history: {error}',
        'de': 'Der Verlauf lässt sich nicht lesen: {error}'},
    'Change the selected schedule; its history stays': {
        'en': 'Change the selected schedule; its history stays',
        'de': 'Den gewählten Zeitplan ändern; sein Verlauf bleibt'},
    'Changed': {
        'en': 'Changed',
        'de': 'Geändert'},
    'Commit the changes to the branch': {
        'en': 'Commit the changes to the branch',
        'de': 'Die Änderungen auf den Branch committen'},
    'Duration': {
        'en': 'Duration',
        'de': 'Dauer'},
    'Each run is a normal start under its rules, with the agent in its one-shot mode. Nobody answers questions at night: with asking off, what is not allowed is refused.': {
        'en': 'Each run is a normal start under its rules, with the agent in its one-shot mode. Nobody answers questions at night: with asking off, what is not allowed is refused.',
        'de': 'Jeder Lauf ist ein gewöhnlicher Start unter seinen Regeln, der Agent in seinem Einmal-Modus. Nachts beantwortet niemand Fragen: Mit Fragen aus wird abgelehnt, was nicht erlaubt ist.'},
    'Edit schedule': {
        'en': 'Edit schedule',
        'de': 'Zeitplan bearbeiten'},
    'Last run': {
        'en': 'Last run',
        'de': 'Letzter Lauf'},
    'Let this host start {agent} by itself as the schedule {name} says? Each run is a normal start under its rules; its questions: {ask}.': {
        'en': 'Let this host start {agent} by itself as the schedule {name} says? Each run is a normal start under its rules; its questions: {ask}.',
        'de': 'Diesen Host {agent} von selbst starten lassen, wie der Zeitplan {name} es sagt? Jeder Lauf ist ein gewöhnlicher Start unter seinen Regeln; seine Fragen: {ask}.'},
    'Next run': {
        'en': 'Next run',
        'de': 'Nächster Lauf'},
    'No report for this run.': {
        'en': 'No report for this run.',
        'de': 'Kein Bericht zu diesem Lauf.'},
    'No report: {error}': {
        'en': 'No report: {error}',
        'de': 'Kein Bericht: {error}'},
    'No runs yet.': {
        'en': 'No runs yet.',
        'de': 'Noch keine Läufe.'},
    'No schedules on {host}. Add one: an agent started on a timetable or a trigger, with a report of each run.': {
        'en': 'No schedules on {host}. Add one: an agent started on a timetable or a trigger, with a report of each run.',
        'de': 'Keine Zeitpläne auf {host}. Fügen Sie einen hinzu: ein Agent, nach Zeitplan oder auf ein Ereignis hin gestartet, mit einem Bericht jedes Laufs.'},
    'Notify when a run ends': {
        'en': 'Notify when a run ends',
        'de': 'Benachrichtigen, wenn ein Lauf endet'},
    'One run of the selected schedule now, as the timer would start it (sandbox-ai schedule run-now)': {
        'en': 'One run of the selected schedule now, as the timer would start it (sandbox-ai schedule run-now)',
        'de': 'Ein Lauf des gewählten Zeitplans jetzt, so wie der Timer ihn starten würde (sandbox-ai schedule run-now)'},
    'Paused: {name}': {
        'en': 'Paused: {name}',
        'de': 'Pausiert: {name}'},
    'Read the schedules again': {
        'en': 'Read the schedules again',
        'de': 'Die Zeitpläne neu lesen'},
    'Remove the schedule {name}? It starts nothing any more; its history and reports go too.': {
        'en': 'Remove the schedule {name}? It starts nothing any more; its history and reports go too.',
        'de': 'Den Zeitplan {name} entfernen? Er startet nichts mehr; sein Verlauf und seine Berichte gehen mit.'},
    'Remove the selected schedule with its history': {
        'en': 'Remove the selected schedule with its history',
        'de': 'Den gewählten Zeitplan mit seinem Verlauf entfernen'},
    'Report of {run}': {
        'en': 'Report of {run}',
        'de': 'Bericht von {run}'},
    'Resumed: {name}': {
        'en': 'Resumed: {name}',
        'de': 'Fortgesetzt: {name}'},
    "Review yesterday's commits": {
        'en': "Review yesterday's commits",
        'de': 'Die Commits von gestern prüfen'},
    'Run now': {
        'en': 'Run now',
        'de': 'Jetzt ausführen'},
    'Runs missed while off': {
        'en': 'Runs missed while off',
        'de': 'Verpasste Läufe (Rechner aus)'},
    'Schedules': {
        'en': 'Schedules',
        'de': 'Zeitpläne'},
    'Start options': {
        'en': 'Start options',
        'de': 'Start-Optionen'},
    'Started: {name}': {
        'en': 'Started: {name}',
        'de': 'Gestartet: {name}'},
    "Show the run's summary and its start's report (sandbox-ai schedule report)": {
        'en': "Show the run's summary and its start's report (sandbox-ai schedule report)",
        'de': 'Die Zusammenfassung des Laufs und den Bericht seines Starts zeigen (sandbox-ai schedule report)'},
    'The runs of the selected schedule with their reports (sandbox-ai schedule history)': {
        'en': 'The runs of the selected schedule with their reports (sandbox-ai schedule history)',
        'de': 'Die Läufe des gewählten Zeitplans mit ihren Berichten (sandbox-ai schedule history)'},
    'The selected schedule goes on; what was due meanwhile is not made up': {
        'en': 'The selected schedule goes on; what was due meanwhile is not made up',
        'de': 'Der gewählte Zeitplan macht weiter; was inzwischen fällig war, wird nicht nachgeholt'},
    'The selected schedule starts nothing until it is resumed': {
        'en': 'The selected schedule starts nothing until it is resumed',
        'de': 'Der gewählte Zeitplan startet nichts, bis er fortgesetzt wird'},
    "The timer runs sandbox-ai schedule tick every minute as that host's user (a systemd user timer or a LaunchAgent): without it no schedule starts by itself (sandbox-ai schedule enable, disable)": {
        'en': "The timer runs sandbox-ai schedule tick every minute as that host's user (a systemd user timer or a LaunchAgent): without it no schedule starts by itself (sandbox-ai schedule enable, disable)",
        'de': 'Der Timer führt jede Minute sandbox-ai schedule tick als Benutzer dieses Hosts aus (ein systemd-Timer des Benutzers oder ein LaunchAgent): ohne ihn startet kein Zeitplan von selbst (sandbox-ai schedule enable, disable)'},
    'Then push it to the remote': {
        'en': 'Then push it to the remote',
        'de': 'Dann zum Remote pushen'},
    'This sandbox-ai has no schedules yet; update it.': {
        'en': 'This sandbox-ai has no schedules yet; update it.',
        'de': 'Dieses sandbox-ai hat noch keine Zeitpläne; aktualisieren Sie es.'},
    'Time limit': {
        'en': 'Time limit',
        'de': 'Zeitlimit'},
    'Timer: off - nothing starts by itself': {
        'en': 'Timer: off - nothing starts by itself',
        'de': 'Timer: aus - nichts startet von selbst'},
    'Timer: on': {
        'en': 'Timer: on',
        'de': 'Timer: an'},
    'Turn off': {
        'en': 'Turn off',
        'de': 'Ausschalten'},
    'Turn on': {
        'en': 'Turn on',
        'de': 'Einschalten'},
    'Turn the timer of this host off? No schedule starts by itself until it is on again.': {
        'en': 'Turn the timer of this host off? No schedule starts by itself until it is on again.',
        'de': 'Den Timer dieses Hosts ausschalten? Kein Zeitplan startet von selbst, bis er wieder an ist.'},
    "Turn the timer of this host on? It runs sandbox-ai schedule tick every minute as that host's user (a systemd user timer or a LaunchAgent).": {
        'en': "Turn the timer of this host on? It runs sandbox-ai schedule tick every minute as that host's user (a systemd user timer or a LaunchAgent).",
        'de': 'Den Timer dieses Hosts einschalten? Er führt jede Minute sandbox-ai schedule tick als Benutzer dieses Hosts aus (ein systemd-Timer des Benutzers oder ein LaunchAgent).'},
    'Turn the timer off…': {
        'en': 'Turn the timer off…',
        'de': 'Timer ausschalten…'},
    'Turn the timer on…': {
        'en': 'Turn the timer on…',
        'de': 'Timer einschalten…'},
    'allow: every question allowed and recorded': {
        'en': 'allow: every question allowed and recorded',
        'de': 'allow: jede Frage erlaubt und festgehalten'},
    'at (HH:MM daily, or YYYY-MM-DD HH:MM once)': {
        'en': 'at (HH:MM daily, or YYYY-MM-DD HH:MM once)',
        'de': 'at (HH:MM täglich, oder JJJJ-MM-TT HH:MM einmal)'},
    'cron (M H DOM MON DOW)': {
        'en': 'cron (M H DOM MON DOW)',
        'de': 'cron (M H TAG MONAT WOCHENTAG)'},
    'every (30m, 2h, 1d)': {
        'en': 'every (30m, 2h, 1d)',
        'de': 'every (30m, 2h, 1d)'},
    'off: refused, nobody answers (the default)': {
        'en': 'off: refused, nobody answers (the default)',
        'de': 'off: abgelehnt, niemand antwortet (Standard)'},
    'on: questions wait for an answer': {
        'en': 'on: questions wait for an answer',
        'de': 'on: Fragen warten auf eine Antwort'},
    'once on wake': {
        'en': 'once on wake',
        'de': 'einmal beim Aufwachen'},
    'only on push': {
        'en': 'only on push',
        'de': 'nur bei einem Push'},
    'skip them': {
        'en': 'skip them',
        'de': 'auslassen'},
    '{count} schedules on {host}. Each run is a normal start under its rules; nobody answers its questions at night.': {
        'en': '{count} schedules on {host}. Each run is a normal start under its rules; nobody answers its questions at night.',
        'de': '{count} Zeitpläne auf {host}. Jeder Lauf ist ein gewöhnlicher Start unter seinen Regeln; nachts beantwortet niemand seine Fragen.'},
    'files: {files}, commits: {commits}': {
        'en': 'files: {files}, commits: {commits}',
        'de': 'Dateien: {files}, Commits: {commits}'},
    'Cost': {
        'en': 'Cost',
        'de': 'Kosten'},
    '{count} of unknown cost': {
        'en': '{count} of unknown cost',
        'de': '{count} mit unbekannten Kosten'},
    'subscription': {
        'en': 'subscription',
        'de': 'Abonnement'},
    '0 (local)': {
        'en': '0 (local)',
        'de': '0 (lokal)'},
    'Model spend': {
        'en': 'Model spend',
        'de': 'Modellkosten'},
    'Raise budget…': {
        'en': 'Raise budget…',
        'de': 'Budget erhöhen…'},
    'Raise budget': {
        'en': 'Raise budget',
        'de': 'Budget erhöhen'},
    'Let the chosen run spend more than its budgets (sandbox-ai spend raise)': {
        'en': 'Let the chosen run spend more than its budgets (sandbox-ai spend raise)',
        'de': 'Dem gewählten Lauf erlauben, mehr als seine Budgets auszugeben (sandbox-ai spend raise)'},
    'Model requests of the last {window}: {cost} ({count} requests). Choose a run for its budgets.': {
        'en': 'Model requests of the last {window}: {cost} ({count} requests). Choose a run for its budgets.',
        'de': 'Modellanfragen der letzten {window}: {cost} ({count} Anfragen). Wählen Sie einen Lauf für seine Budgets.'},
    'Choose a run for what its model requests cost and its budgets.': {
        'en': 'Choose a run for what its model requests cost and its budgets.',
        'de': 'Wählen Sie einen Lauf, um zu sehen, was seine Modellanfragen kosten, und seine Budgets.'},
    'No model request of {name} counted yet (the connection proxy counts them).': {
        'en': 'No model request of {name} counted yet (the connection proxy counts them).',
        'de': 'Noch keine Modellanfrage von {name} gezählt (der Verbindungs-Proxy zählt sie).'},
    '{name}: {cost} so far - {count} model requests': {
        'en': '{name}: {cost} so far - {count} model requests',
        'de': '{name}: bisher {cost} - {count} Modellanfragen'},
    'No budget: --budget USD at the start, or sandbox-ai spend limit set.': {
        'en': 'No budget: --budget USD at the start, or sandbox-ai spend limit set.',
        'de': 'Kein Budget: --budget USD beim Start, oder sandbox-ai spend limit set.'},
    'A budget is used up: its model requests are refused until it is raised.': {
        'en': 'A budget is used up: its model requests are refused until it is raised.',
        'de': 'Ein Budget ist aufgebraucht: seine Modellanfragen werden abgelehnt, bis es erhöht wird.'},
    'No price for {models}: counted in tokens only.': {
        'en': 'No price for {models}: counted in tokens only.',
        'de': 'Kein Preis für {models}: nur in Tokens gezählt.'},
    '{count} request(s) at the fallback price USD {price_in} in / USD {price_out} out per million tokens: no price for {models}.': {
        'en': '{count} request(s) at the fallback price USD {price_in} in / USD {price_out} out per million tokens: no price for {models}.',
        'de': '{count} Anfragen zum Ersatzpreis USD {price_in} Eingabe / USD {price_out} Ausgabe je Million Tokens: kein Preis für {models}.'},
    '{percent} % of USD {usd} - {label}': {
        'en': '{percent} % of USD {usd} - {label}',
        'de': '{percent} % von USD {usd} - {label}'},
    '{label}: {percent} % used': {
        'en': '{label}: {percent} % used',
        'de': '{label}: {percent} % verbraucht'},
    'USD more for {name}:': {
        'en': 'USD more for {name}:',
        'de': 'USD mehr für {name}:'},
    'Let {name} spend USD {usd} more than its budgets? Its refused model requests go again.': {
        'en': 'Let {name} spend USD {usd} more than its budgets? Its refused model requests go again.',
        'de': '{name} USD {usd} mehr als seine Budgets ausgeben lassen? Seine abgelehnten Modellanfragen gehen dann wieder.'},
    'Budget raised': {
        'en': 'Budget raised',
        'de': 'Budget erhöht'},
    'Budget nearly or all used': {
        'en': 'Budget nearly or all used',
        'de': 'Budget fast oder ganz verbraucht'},
    'Model spend (sandbox-ai spend)': {
        'en': 'Model spend (sandbox-ai spend)',
        'de': 'Modellkosten (sandbox-ai spend)'},
    'Model spend: {cost}.': {
        'en': 'Model spend: {cost}.',
        'de': 'Modellkosten: {cost}.'},
    "measured on this use case's tasks": {
        'en': "measured on this use case's tasks",
        'de': 'an den Aufgaben dieses Einsatzzwecks gemessen'},
    "from other tasks than this use case's own": {
        'en': "from other tasks than this use case's own",
        'de': 'aus anderen Aufgaben als denen dieses Einsatzzwecks'},
    'Coding and debugging': {
        'en': 'Coding and debugging',
        'de': 'Programmieren und Fehlersuche'},
    'Sandbox behaviour': {
        'en': 'Sandbox behaviour',
        'de': 'Sandbox-Verhalten'},
    'Code review': {
        'en': 'Code review',
        'de': 'Code-Review'},
    'Security and reverse engineering': {
        'en': 'Security and reverse engineering',
        'de': 'Sicherheit und Reverse Engineering'},
    'Large codebase': {
        'en': 'Large codebase',
        'de': 'Große Codebasis'},
    'Building from a spec': {
        'en': 'Building from a spec',
        'de': 'Bauen nach Spezifikation'},
    'Ops: containers, CI, shell': {
        'en': 'Ops: containers, CI, shell',
        'de': 'Ops: Container, CI, Shell'},
    'Small fast jobs': {
        'en': 'Small fast jobs',
        'de': 'Kleine schnelle Aufgaben'},
    'Vision': {
        'en': 'Vision',
        'de': 'Bilder (Vision)'},
    'Teams and helpers': {
        'en': 'Teams and helpers',
        'de': 'Teams und Helfer'},
    'Recovery: compaction and resume': {
        'en': 'Recovery: compaction and resume',
        'de': 'Weiterarbeiten: Kompaktierung und Fortsetzen'},
    "No data yet, and no model of this host's servers to go by: choose the model yourself.": {
        'en': "No data yet, and no model of this host's servers to go by: choose the model yourself.",
        'de': 'Noch keine Daten, und kein Modell der Server dieses Hosts, an das man sich halten kann: Wählen Sie das Modell selbst.'},
    "Nothing of this use case's table is on this host's servers: choose the model yourself.": {
        'en': "Nothing of this use case's table is on this host's servers: choose the model yourself.",
        'de': 'Nichts aus der Tabelle dieses Einsatzzwecks ist auf den Servern dieses Hosts: Wählen Sie das Modell selbst.'},
    'rank {rank}': {
        'en': 'rank {rank}',
        'de': 'Rang {rank}'},
    'nearest: the choice for {use_case}': {
        'en': 'nearest: the choice for {use_case}',
        'de': 'nächstliegend: die Wahl für {use_case}'},
    'nearest: by the traffic light, nothing measured for it': {
        'en': 'nearest: by the traffic light, nothing measured for it',
        'de': 'nächstliegend: nach der Ampel, nichts dafür gemessen'},
    'Choice: {model} in {harness} ({where})': {
        'en': 'Choice: {model} in {harness} ({where})',
        'de': 'Wahl: {model} in {harness} ({where})'},
    'Settings overriding the model profile: {settings}': {
        'en': 'Settings overriding the model profile: {settings}',
        'de': 'Einstellungen, die das Modellprofil überschreiben: {settings}'},
    'What we know: use case {name}': {
        'en': 'What we know: use case {name}',
        'de': 'Was wir wissen: Einsatzzweck {name}'},
    'use case {name}': {
        'en': 'use case {name}',
        'de': 'Einsatzzweck {name}'},
    'Use case': {
        'en': 'Use case',
        'de': 'Einsatzzweck'},
    'none: choose the agent and the model yourself': {
        'en': 'none: choose the agent and the model yourself',
        'de': 'keiner: Agent und Modell selbst wählen'},
    "Picks the model and agent sandbox-ai's local-model research found best for this kind of work among this host's servers (what is loaded, what fits), and its settings for them: --use-case": {
        'en': "Picks the model and agent sandbox-ai's local-model research found best for this kind of work among this host's servers (what is loaded, what fits), and its settings for them: --use-case",
        'de': 'Wählt das Modell und den Agenten, die die Forschung von sandbox-ai zu lokalen Modellen für diese Art Arbeit am besten fand, unter den Servern dieses Hosts (was geladen ist, was passt), und seine Einstellungen dafür: --use-case'},
    'This sandbox-ai has no use cases yet (sandbox-ai llm recommend): update it': {
        'en': 'This sandbox-ai has no use cases yet (sandbox-ai llm recommend): update it',
        'de': 'Dieses sandbox-ai kennt noch keine Einsatzzwecke (sandbox-ai llm recommend): Aktualisieren Sie es'},
    "The agent chosen is not the one measured: the use case's settings apply where its table has this model in this agent.": {
        'en': "The agent chosen is not the one measured: the use case's settings apply where its table has this model in this agent.",
        'de': 'Der gewählte Agent ist nicht der gemessene: die Einstellungen des Einsatzzwecks gelten, wo seine Tabelle dieses Modell in diesem Agenten hat.'},
    'A use case chooses among the models of a server of yours: choose an LLM server first (LLM server), or add one on the LLM servers page.': {
        'en': 'A use case chooses among the models of a server of yours: choose an LLM server first (LLM server), or add one on the LLM servers page.',
        'de': 'Ein Einsatzzweck wählt unter den Modellen eines Ihrer Server: Wählen Sie zuerst einen LLM-Server (LLM-Server) oder fügen Sie einen auf der Seite LLM-Server hinzu.'},
    '{name} with use case {use_case}': {
        'en': '{name} with use case {use_case}',
        'de': '{name} mit Einsatzzweck {use_case}'},
    'use case {use_case} for {model}': {
        'en': 'use case {use_case} for {model}',
        'de': 'Einsatzzweck {use_case} für {model}'},
    "Model profile: {name} (the use case's settings: no profile of its own)": {
        'en': "Model profile: {name} (the use case's settings: no profile of its own)",
        'de': 'Modellprofil: {name} (die Einstellungen des Einsatzzwecks: kein eigenes Profil)'},
    'not said': {
        'en': 'not said',
        'de': 'nicht angegeben'},
    'Memory (GB)': {
        'en': 'Memory (GB)',
        'de': 'Speicher (GB)'},
    "The server's memory (RAM, or the GPU's VRAM), for what fits it: a model needs about its size and a quarter more, against three quarters of this (sandbox-ai llm recommend, the Board's use case). Not said: this computer's for a server on its loopback, else not known": {
        'en': "The server's memory (RAM, or the GPU's VRAM), for what fits it: a model needs about its size and a quarter more, against three quarters of this (sandbox-ai llm recommend, the Board's use case). Not said: this computer's for a server on its loopback, else not known",
        'de': 'Der Speicher des Servers (RAM oder der VRAM der GPU), für das, was hineinpasst: Ein Modell braucht etwa seine Größe und ein Viertel mehr, gegen drei Viertel davon (sandbox-ai llm recommend, der Einsatzzweck des Boards). Nicht angegeben: der dieses Rechners für einen Server auf seinem Loopback, sonst nicht bekannt'},
    'at the start': {
        'en': 'at the start',
        'de': 'beim Start'},
    'taken by hand': {
        'en': 'taken by hand',
        'de': 'von Hand'},
    'periodic': {
        'en': 'periodic',
        'de': 'regelmäßig'},
    'before a restore': {
        'en': 'before a restore',
        'de': 'vor einer Wiederherstellung'},
    '{changed} changed, {added} added, {deleted} deleted': {
        'en': '{changed} changed, {added} added, {deleted} deleted',
        'de': '{changed} geändert, {added} hinzugekommen, {deleted} gelöscht'},
    'Put the workspaces of {name} back as they were at {time}? Files changed since then: {changed} (their content of then comes back); added since: {added} (removed); deleted since: {deleted} (put back) - listed below. A checkpoint of the state now is taken first, so this can be undone.': {
        'en': 'Put the workspaces of {name} back as they were at {time}? Files changed since then: {changed} (their content of then comes back); added since: {added} (removed); deleted since: {deleted} (put back) - listed below. A checkpoint of the state now is taken first, so this can be undone.',
        'de': 'Die Arbeitsordner von {name} auf den Stand von {time} zurücksetzen? Seitdem geänderte Dateien: {changed} (ihr damaliger Inhalt kommt zurück); seitdem hinzugekommene: {added} (werden entfernt); seitdem gelöschte: {deleted} (werden wiederhergestellt) - unten aufgeführt. Zuerst wird ein Sicherungspunkt des jetzigen Stands angelegt, so lässt sich das rückgängig machen.'},
    'Checkpoints': {
        'en': 'Checkpoints',
        'de': 'Sicherungspunkte'},
    'Changes': {
        'en': 'Changes',
        'de': 'Änderungen'},
    'Restore…': {
        'en': 'Restore…',
        'de': 'Wiederherstellen…'},
    'Take one now': {
        'en': 'Take one now',
        'de': 'Jetzt einen anlegen'},
    'why (optional)': {
        'en': 'why (optional)',
        'de': 'warum (optional)'},
    'Label': {
        'en': 'Label',
        'de': 'Bezeichnung'},
    'Restore only these paths (optional, separated by commas): src/app.py, /work/docs': {
        'en': 'Restore only these paths (optional, separated by commas): src/app.py, /work/docs',
        'de': 'Nur diese Pfade wiederherstellen (optional, durch Kommas getrennt): src/app.py, /work/docs'},
    'Restore only these paths': {
        'en': 'Restore only these paths',
        'de': 'Nur diese Pfade wiederherstellen'},
    'Comparing…': {
        'en': 'Comparing…',
        'de': 'Wird verglichen…'},
    'Changed since {id} ({time}):': {
        'en': 'Changed since {id} ({time}):',
        'de': 'Geändert seit {id} ({time}):'},
    'Reading what a restore changes…': {
        'en': 'Reading what a restore changes…',
        'de': 'Was eine Wiederherstellung ändert, wird gelesen…'},
    'Restoring…': {
        'en': 'Restoring…',
        'de': 'Wird wiederhergestellt…'},
    '{id} restored; undo it by restoring {before}.': {
        'en': '{id} restored; undo it by restoring {before}.',
        'de': '{id} wiederhergestellt; rückgängig machen: {before} wiederherstellen.'},
    'Deleting…': {
        'en': 'Deleting…',
        'de': 'Wird gelöscht…'},
    'Taking a checkpoint…': {
        'en': 'Taking a checkpoint…',
        'de': 'Sicherungspunkt wird angelegt…'},
    'Checkpoint {id} taken: {files} files.': {
        'en': 'Checkpoint {id} taken: {files} files.',
        'de': 'Sicherungspunkt {id} angelegt: {files} Dateien.'},
    'Checkpoints of {name}': {
        'en': 'Checkpoints of {name}',
        'de': 'Sicherungspunkte von {name}'},
    'Taken on the host, where the sandbox cannot reach them: one when a start begins (before its agent writes), others every few minutes or by hand. A restore shows what changes first and takes a checkpoint of the state now before it writes, so it can be undone.': {
        'en': 'Taken on the host, where the sandbox cannot reach them: one when a start begins (before its agent writes), others every few minutes or by hand. A restore shows what changes first and takes a checkpoint of the state now before it writes, so it can be undone.',
        'de': 'Auf dem Host angelegt, wo die Sandbox sie nicht erreicht: einer, wenn ein Start beginnt (bevor sein Agent schreibt), weitere alle paar Minuten oder von Hand. Eine Wiederherstellung zeigt zuerst, was sich ändert, und legt vor dem Schreiben einen Sicherungspunkt des jetzigen Stands an, so lässt sie sich rückgängig machen.'},
    'Taken': {
        'en': 'Taken',
        'de': 'Angelegt'},
    'Label / folders': {
        'en': 'Label / folders',
        'de': 'Bezeichnung / Ordner'},
    'Checkpoint': {
        'en': 'Checkpoint',
        'de': 'Sicherungspunkt'},
    'What changed in the workspaces since the selected checkpoint ({command})': {
        'en': 'What changed in the workspaces since the selected checkpoint ({command})',
        'de': 'Was sich in den Arbeitsordnern seit dem gewählten Sicherungspunkt geändert hat ({command})'},
    'Put the workspaces back as the selected checkpoint holds them: what changes is shown and asked first ({command})': {
        'en': 'Put the workspaces back as the selected checkpoint holds them: what changes is shown and asked first ({command})',
        'de': 'Die Arbeitsordner auf den Stand des gewählten Sicherungspunkts zurücksetzen: was sich ändert, wird zuerst gezeigt und erfragt ({command})'},
    'Remove the selected checkpoint and what only it holds ({command})': {
        'en': 'Remove the selected checkpoint and what only it holds ({command})',
        'de': 'Den gewählten Sicherungspunkt entfernen und was nur er enthält ({command})'},
    'Take a checkpoint of the workspaces now, with the label given ({command})': {
        'en': 'Take a checkpoint of the workspaces now, with the label given ({command})',
        'de': 'Jetzt einen Sicherungspunkt der Arbeitsordner anlegen, mit der angegebenen Bezeichnung ({command})'},
    'Choose a checkpoint.': {
        'en': 'Choose a checkpoint.',
        'de': 'Wählen Sie einen Sicherungspunkt.'},
    'No checkpoints of {name} yet.': {
        'en': 'No checkpoints of {name} yet.',
        'de': 'Noch keine Sicherungspunkte von {name}.'},
    '{count} checkpoints; the newest first.': {
        'en': '{count} checkpoints; the newest first.',
        'de': '{count} Sicherungspunkte; der neueste zuerst.'},
    'Not compared: {error}': {
        'en': 'Not compared: {error}',
        'de': 'Nicht verglichen: {error}'},
    'Not restored: {error}': {
        'en': 'Not restored: {error}',
        'de': 'Nicht wiederhergestellt: {error}'},
    'Nothing to restore: the folders are as they were.': {
        'en': 'Nothing to restore: the folders are as they were.',
        'de': 'Nichts wiederherzustellen: die Ordner sind, wie sie waren.'},
    '{name} runs: its agent may write while the restore runs - pause it first.': {
        'en': '{name} runs: its agent may write while the restore runs - pause it first.',
        'de': '{name} läuft: sein Agent kann während der Wiederherstellung schreiben - pausieren Sie ihn zuerst.'},
    'Restore {id}': {
        'en': 'Restore {id}',
        'de': '{id} wiederherstellen'},
    'Delete {id}': {
        'en': 'Delete {id}',
        'de': '{id} löschen'},
    'Delete the checkpoint {id} of {name} ({time})? What only it holds is gone for good.': {
        'en': 'Delete the checkpoint {id} of {name} ({time})? What only it holds is gone for good.',
        'de': 'Den Sicherungspunkt {id} von {name} ({time}) löschen? Was nur er enthält, ist endgültig weg.'},
    'Not deleted: {error}': {
        'en': 'Not deleted: {error}',
        'de': 'Nicht gelöscht: {error}'},
    'Not taken: {error}': {
        'en': 'Not taken: {error}',
        'de': 'Nicht angelegt: {error}'},
    'Workspace checkpoints': {
        'en': 'Workspace checkpoints',
        'de': 'Sicherungspunkte der Arbeitsordner'},
    'Checkpoints…': {
        'en': 'Checkpoints…',
        'de': 'Sicherungspunkte…'},
    "Only for starts of agents: an MCP server's sandbox has no checkpoints.": {
        'en': "Only for starts of agents: an MCP server's sandbox has no checkpoints.",
        'de': 'Nur für Starts von Agenten: die Sandbox eines MCP-Servers hat keine Sicherungspunkte.'},
    'This sandbox-ai has no checkpoints yet ({command}): update it.': {
        'en': 'This sandbox-ai has no checkpoints yet ({command}): update it.',
        'de': 'Dieses sandbox-ai hat noch keine Sicherungspunkte ({command}): aktualisieren Sie es.'},
    "See the selected start's workspaces as they were when it began (and later), and put them back after a preview - undo what its agent did ({command})": {
        'en': "See the selected start's workspaces as they were when it began (and later), and put them back after a preview - undo what its agent did ({command})",
        'de': 'Die Arbeitsordner des gewählten Starts sehen, wie sie bei seinem Beginn (und später) waren, und sie nach einer Vorschau zurücksetzen - macht rückgängig, was sein Agent getan hat ({command})'},
    '(binary: not shown)': {
        'en': '(binary: not shown)',
        'de': '(binär: nicht gezeigt)'},
    '(not shown)': {
        'en': '(not shown)',
        'de': '(nicht gezeigt)'},
    '* where this agent keeps its sessions is not verified against its source: its files are listed as they look': {
        'en': '* where this agent keeps its sessions is not verified against its source: its files are listed as they look',
        'de': '* wo dieser Agent seine Sitzungen ablegt, ist nicht an seinem Quellcode geprüft: seine Dateien werden gelistet, wie sie aussehen'},
    'A start of {host}: its archive is written there ({command} on that host, or the web interface).': {
        'en': 'A start of {host}: its archive is written there ({command} on that host, or the web interface).',
        'de': 'Ein Start von {host}: sein Archiv wird dort geschrieben ({command} auf diesem Host, oder die Weboberfläche).'},
    'Archives (*.tar.gz)': {
        'en': 'Archives (*.tar.gz)',
        'de': 'Archive (*.tar.gz)'},
    'Choose a file.': {
        'en': 'Choose a file.',
        'de': 'Wählen Sie eine Datei.'},
    "Export the start's folder": {
        'en': "Export the start's folder",
        'de': 'Den Ordner des Starts exportieren'},
    'Find in the text': {
        'en': 'Find in the text',
        'de': 'Im Text suchen'},
    'In full': {
        'en': 'In full',
        'de': 'Vollständig'},
    'It ended without keeping its HOME: there is nothing to read.': {
        'en': 'It ended without keeping its HOME: there is nothing to read.',
        'de': 'Er endete, ohne sein HOME aufzubewahren: Es gibt nichts zu lesen.'},
    'Its memory as the agent has it now, in its HOME: {path}': {
        'en': 'Its memory as the agent has it now, in its HOME: {path}',
        'de': 'Sein Gedächtnis, wie der Agent es jetzt hat, in seinem HOME: {path}'},
    'Left out ({count}):': {
        'en': 'Left out ({count}):',
        'de': 'Weggelassen ({count}):'},
    'Memory of {name}': {
        'en': 'Memory of {name}',
        'de': 'Gedächtnis von {name}'},
    'Memory…': {
        'en': 'Memory…',
        'de': 'Gedächtnis…'},
    'Agent memory': {
        'en': 'Agent memory',
        'de': 'Gedächtnis des Agenten'},
    'No memory files yet.': {
        'en': 'No memory files yet.',
        'de': 'Noch keine Gedächtnisdateien.'},
    'No session files yet.': {
        'en': 'No session files yet.',
        'de': 'Noch keine Sitzungsdateien.'},
    'Not found: {text}': {
        'en': 'Not found: {text}',
        'de': 'Nicht gefunden: {text}'},
    'Nothing to show as a conversation.': {
        'en': 'Nothing to show as a conversation.',
        'de': 'Nichts als Gespräch zu zeigen.'},
    'Only a kept start (a session) has a folder to export: a run without one keeps nothing.': {
        'en': 'Only a kept start (a session) has a folder to export: a run without one keeps nothing.',
        'de': 'Nur ein aufbewahrter Start (eine Sitzung) hat einen Ordner zum Exportieren: ein Lauf ohne ihn behält nichts.'},
    'Only a kept start of this machine has a folder to export here.': {
        'en': 'Only a kept start of this machine has a folder to export here.',
        'de': 'Nur ein aufbewahrter Start dieses Rechners hat hier einen Ordner zum Exportieren.'},
    "Only for starts of agents: an MCP server's sandbox has no agent's memory or session files.": {
        'en': "Only for starts of agents: an MCP server's sandbox has no agent's memory or session files.",
        'de': 'Nur für Starts von Agenten: die Sandbox eines MCP-Servers hat kein Gedächtnis eines Agenten und keine Sitzungsdateien.'},
    'Session files': {
        'en': 'Session files',
        'de': 'Sitzungsdateien'},
    'Session files of {name}': {
        'en': 'Session files of {name}',
        'de': 'Sitzungsdateien von {name}'},
    'Session files…': {
        'en': 'Session files…',
        'de': 'Sitzungsdateien…'},
    "The agents' own session files in the selected start's HOME, one shown as a conversation; its folder exported as one archive ({command})": {
        'en': "The agents' own session files in the selected start's HOME, one shown as a conversation; its folder exported as one archive ({command})",
        'de': 'Die eigenen Sitzungsdateien der Agenten im HOME des gewählten Starts, eine als Gespräch gezeigt; sein Ordner als ein Archiv exportiert ({command})'},
    "The agents' session files in its HOME: {path}": {
        'en': "The agents' session files in its HOME: {path}",
        'de': 'Die Sitzungsdateien der Agenten in seinem HOME: {path}'},
    "The selected start's agent memory: its memory file and auto memory - the live copy while it runs, else what went back to the project's memory store ({command})": {
        'en': "The selected start's agent memory: its memory file and auto memory - the live copy while it runs, else what went back to the project's memory store ({command})",
        'de': 'Das Gedächtnis des Agenten des gewählten Starts: seine Gedächtnisdatei und sein Auto-Gedächtnis - die aktuelle Kopie, solange er läuft, sonst was in den Gedächtnisspeicher des Projekts zurückging ({command})'},
    "This sandbox-ai cannot read a start's memory and session files yet ({command}): update it.": {
        'en': "This sandbox-ai cannot read a start's memory and session files yet ({command}): update it.",
        'de': 'Dieses sandbox-ai kann Gedächtnis und Sitzungsdateien eines Starts noch nicht lesen ({command}): aktualisieren Sie es.'},
    'Tool input and output in full, not shortened ({command})': {
        'en': 'Tool input and output in full, not shortened ({command})',
        'de': 'Werkzeugein- und -ausgaben vollständig, nicht gekürzt ({command})'},
    'Type a text to find.': {
        'en': 'Type a text to find.',
        'de': 'Geben Sie einen Text zum Suchen ein.'},
    "What went back to the project's memory store: {path}": {
        'en': "What went back to the project's memory store: {path}",
        'de': 'Was in den Gedächtnisspeicher des Projekts zurückging: {path}'},
    'Which copy': {
        'en': 'Which copy',
        'de': 'Welche Kopie'},
    "Write the start's folder - its records and its HOME as its agent left it - as a new archive; logins and keys are left out and listed ({command})": {
        'en': "Write the start's folder - its records and its HOME as its agent left it - as a new archive; logins and keys are left out and listed ({command})",
        'de': 'Den Ordner des Starts - seine Aufzeichnungen und sein HOME, wie sein Agent es hinterließ - als neues Archiv schreiben; Anmeldungen und Schlüssel werden weggelassen und gelistet ({command})'},
    'Writing {path}…': {
        'en': 'Writing {path}…',
        'de': '{path} wird geschrieben…'},
    'assistant': {
        'en': 'assistant',
        'de': 'Assistent'},
    'automatic: the HOME while it runs, else the store': {
        'en': 'automatic: the HOME while it runs, else the store',
        'de': 'automatisch: das HOME, solange er läuft, sonst der Speicher'},
    'event': {
        'en': 'event',
        'de': 'Ereignis'},
    'note': {
        'en': 'note',
        'de': 'Hinweis'},
    'system': {
        'en': 'system',
        'de': 'System'},
    'the copy in its HOME': {
        'en': 'the copy in its HOME',
        'de': 'die Kopie in seinem HOME'},
    "the project's memory store": {
        'en': "the project's memory store",
        'de': 'der Gedächtnisspeicher des Projekts'},
    'tool call': {
        'en': 'tool call',
        'de': 'Werkzeugaufruf'},
    'user': {
        'en': 'user',
        'de': 'Benutzer'},
    '{count} files ({size}) written to {path}': {
        'en': '{count} files ({size}) written to {path}',
        'de': '{count} Dateien ({size}) nach {path} geschrieben'},
    '{count} files.': {
        'en': '{count} files.',
        'de': '{count} Dateien.'},
    '{path} is there already: choose a new file (nothing is overwritten).': {
        'en': '{path} is there already: choose a new file (nothing is overwritten).',
        'de': '{path} gibt es schon: Wählen Sie eine neue Datei (nichts wird überschrieben).'},
    'Write the folder of {name} - its records and its HOME as its agent left it (transcripts, memory, what it kept) - into {path}? Logins and keys are left out.': {
        'en': 'Write the folder of {name} - its records and its HOME as its agent left it (transcripts, memory, what it kept) - into {path}? Logins and keys are left out.',
        'de': 'Den Ordner von {name} - seine Aufzeichnungen und sein HOME, wie sein Agent es hinterließ (Transkripte, Gedächtnis, was er behielt) - nach {path} schreiben? Anmeldungen und Schlüssel werden weggelassen.'},
    'More options': {
        'en': 'More options',
        'de': 'Weitere Optionen'},
    '{count} set': {
        'en': '{count} set',
        'de': '{count} gesetzt'},
    'Options that seldom need to be set; Enter or Space shows or folds them': {
        'en': 'Options that seldom need to be set; Enter or Space shows or folds them',
        'de': 'Optionen, die selten gesetzt werden müssen; Eingabe oder Leertaste zeigt sie oder klappt sie ein'},
    'Options that seldom need to be set: shown or folded away (kept for this kind of part while the app runs)': {
        'en': 'Options that seldom need to be set: shown or folded away (kept for this kind of part while the app runs)',
        'de': 'Optionen, die selten gesetzt werden müssen: gezeigt oder eingeklappt (für diese Art von Baustein gemerkt, solange die App läuft)'},
    'Not changed: another host was chosen meanwhile.': {
        'en': 'Not changed: another host was chosen meanwhile.',
        'de': 'Nicht geändert: Inzwischen wurde ein anderer Host gewählt.'},
    '{host} did not answer, so its folder {folder} was not looked at: nothing changed. {error}': {
        'en': '{host} did not answer, so its folder {folder} was not looked at: nothing changed. {error}',
        'de': '{host} hat nicht geantwortet, also wurde sein Ordner {folder} nicht angesehen: Nichts wurde geändert. {error}'},
    "{path} on {host} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: this board's settings stay; on {host} it starts as shown.)": {
        'en': "{path} on {host} has a project file of its own (.sandbox-ai.json). Load it into the board? (Keep: this board's settings stay; on {host} it starts as shown.)",
        'de': '{path} auf {host} hat eine eigene Projektdatei (.sandbox-ai.json). In das Board laden? (Behalten: Die Einstellungen dieses Boards bleiben; auf {host} startet es wie gezeigt.)'},
    '{path} on {host} has a project file of its own that this board does not show: on {host} the board starts as shown (--no-config).': {
        'en': '{path} on {host} has a project file of its own that this board does not show: on {host} the board starts as shown (--no-config).',
        'de': '{path} auf {host} hat eine eigene Projektdatei, die dieses Board nicht zeigt: Auf {host} startet das Board wie gezeigt (--no-config).'},
    "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s. Open project folder… lists {host}'s folders.": {
        'en': "{path} is this computer's, but the board starts on {host}: its folders and files are {host}'s. Open project folder… lists {host}'s folders.",
        'de': '{path} gehört zu diesem Rechner, aber das Board startet auf {host}: Seine Ordner und Dateien sind die von {host}. Projektordner öffnen… listet die Ordner von {host} auf.'},
    'This preset holds paths of {host} ({paths}): at its next use each is offered as the default, to change for another project or host.': {
        'en': 'This preset holds paths of {host} ({paths}): at its next use each is offered as the default, to change for another project or host.',
        'de': 'Diese Vorlage enthält Pfade von {host} ({paths}): Bei der nächsten Verwendung wird jeder als Standard angeboten, zu ändern für ein anderes Projekt oder einen anderen Host.'},
    'Devices of {host}: {devices}.': {
        'en': 'Devices of {host}: {devices}.',
        'de': 'Geräte von {host}: {devices}.'},
    'Registered on {host} by name (another host needs them too): {names}.': {
        'en': 'Registered on {host} by name (another host needs them too): {names}.',
        'de': 'Auf {host} mit Namen registriert (ein anderer Host braucht sie auch): {names}.'},
    'Cannot drop here: {why}': {
        'en': 'Cannot drop here: {why}',
        'de': 'Hier kann nicht abgelegt werden: {why}'},
    "Drop: choose where to move {count} item(s) - this pane's places and recent folders.": {
        'en': "Drop: choose where to move {count} item(s) - this pane's places and recent folders.",
        'de': 'Ablegen: Wählen Sie, wohin {count} Einträge verschoben werden - die Orte und zuletzt besuchten Ordner dieses Bereichs.'},
    "Drop: choose where to copy {count} item(s) - this pane's places and recent folders (with Shift: move).": {
        'en': "Drop: choose where to copy {count} item(s) - this pane's places and recent folders (with Shift: move).",
        'de': 'Ablegen: Wählen Sie, wohin {count} Einträge kopiert werden - die Orte und zuletzt besuchten Ordner dieses Bereichs (mit Umschalt: verschieben).'},
    "Drop: choose where to copy {count} item(s) - this pane's places and recent folders.": {
        'en': "Drop: choose where to copy {count} item(s) - this pane's places and recent folders.",
        'de': 'Ablegen: Wählen Sie, wohin {count} Einträge kopiert werden - die Orte und zuletzt besuchten Ordner dieses Bereichs.'},
    'The drag ended without a drop (Esc, or let go where nothing takes it): nothing was copied or moved.': {
        'en': 'The drag ended without a drop (Esc, or let go where nothing takes it): nothing was copied or moved.',
        'de': 'Das Ziehen endete ohne Ablegen (Esc, oder dort losgelassen, wo nichts es annimmt): Nichts wurde kopiert oder verschoben.'},
    "Other programs get nothing of a remote system's files: copy them to this machine first (F5 into a folder of this machine), then drag them from there.": {
        'en': "Other programs get nothing of a remote system's files: copy them to this machine first (F5 into a folder of this machine), then drag them from there.",
        'de': 'Andere Programme bekommen nichts von den Dateien eines entfernten Systems: Kopieren Sie sie zuerst auf diesen Rechner (F5 in einen Ordner dieses Rechners) und ziehen Sie sie von dort.'},
    "Dragged items other programs get: {count} of {total}. Never a link, a special file or a folder that holds a sandbox's folder; out of an agent's folder only plain files that are not executable (as copies).": {
        'en': "Dragged items other programs get: {count} of {total}. Never a link, a special file or a folder that holds a sandbox's folder; out of an agent's folder only plain files that are not executable (as copies).",
        'de': 'Gezogene Einträge, die andere Programme bekommen: {count} von {total}. Nie einen Link, eine Spezialdatei oder einen Ordner, der den Ordner einer Sandbox enthält; aus dem Ordner eines Agenten nur einfache Dateien, die nicht ausführbar sind (als Kopien).'},
    'these items were dragged in another window of the app (or that drag has ended); copy and paste them instead.': {
        'en': 'these items were dragged in another window of the app (or that drag has ended); copy and paste them instead.',
        'de': 'diese Einträge wurden in einem anderen Fenster der App gezogen (oder dieses Ziehen ist vorbei); kopieren Sie sie stattdessen und fügen Sie sie ein.'},
    'only files of this machine can be dropped here (not web addresses or files of other systems).': {
        'en': 'only files of this machine can be dropped here (not web addresses or files of other systems).',
        'de': 'hier können nur Dateien dieses Rechners abgelegt werden (keine Webadressen und keine Dateien anderer Systeme).'},
    'no folder is shown in this pane yet.': {
        'en': 'no folder is shown in this pane yet.',
        'de': 'dieser Bereich zeigt noch keinen Ordner.'},
    'a copy, move or delete is running; drop once it has finished (or cancel it).': {
        'en': 'a copy, move or delete is running; drop once it has finished (or cancel it).',
        'de': 'ein Kopieren, Verschieben oder Löschen läuft; legen Sie ab, wenn es fertig ist (oder brechen Sie es ab).'},
    'the folder is still being listed; drop once it is shown.': {
        'en': 'the folder is still being listed; drop once it is shown.',
        'de': 'der Ordner wird noch aufgelistet; legen Sie ab, sobald er gezeigt wird.'},
    'they are already in this folder.': {
        'en': 'they are already in this folder.',
        'de': 'sie sind schon in diesem Ordner.'},
    'a folder cannot go into itself.': {
        'en': 'a folder cannot go into itself.',
        'de': 'ein Ordner kann nicht in sich selbst abgelegt werden.'},
    'Where the drop goes': {
        'en': 'Where the drop goes',
        'de': 'Wohin das Abgelegte geht'},
    'Move {count} item(s) into…': {
        'en': 'Move {count} item(s) into…',
        'de': '{count} Einträge verschieben nach…'},
    'Copy {count} item(s) into…': {
        'en': 'Copy {count} item(s) into…',
        'de': '{count} Einträge kopieren nach…'},
    'Recent folders': {
        'en': 'Recent folders',
        'de': 'Zuletzt besuchte Ordner'},
    'Nothing was dropped: no place was chosen.': {
        'en': 'Nothing was dropped: no place was chosen.',
        'de': 'Nichts wurde abgelegt: Kein Ort wurde gewählt.'},
    'Nothing was dropped: {path} was shown too late.': {
        'en': 'Nothing was dropped: {path} was shown too late.',
        'de': 'Nichts wurde abgelegt: {path} wurde zu spät gezeigt.'},
    'only files open in the editor - {names}: a folder, a link or a special file.': {
        'en': 'only files open in the editor - {names}: a folder, a link or a special file.',
        'de': 'nur Dateien öffnen sich im Editor - {names}: ein Ordner, ein Link oder eine Spezialdatei.'},
    'Only files open in the editor - {names}: a folder, a link or a special file.': {
        'en': 'Only files open in the editor - {names}: a folder, a link or a special file.',
        'de': 'Nur Dateien öffnen sich im Editor - {names}: ein Ordner, ein Link oder eine Spezialdatei.'},
    '{count} more file(s) not opened: at most {limit} at once.': {
        'en': '{count} more file(s) not opened: at most {limit} at once.',
        'de': '{count} weitere Dateien nicht geöffnet: höchstens {limit} auf einmal.'},
    'Type a folder and press Enter; files dropped here go into the folder shown. {shortcut} gets here.': {
        'en': 'Type a folder and press Enter; files dropped here go into the folder shown. {shortcut} gets here.',
        'de': 'Ordner eingeben und Enter drücken; hier abgelegte Dateien gehen in den gezeigten Ordner. {shortcut} springt hierher.'},
    'Choose what this pane lists ({shortcut}; Alt+Down opens the list)': {
        'en': 'Choose what this pane lists ({shortcut}; Alt+Down opens the list)',
        'de': 'Wählen, was dieser Bereich auflistet ({shortcut}; Alt+Down öffnet die Liste)'},
    # the logins of the sessions (session_logins_view.py) and the Board's Login from (board.py, board_view.py)
    'Subscription logins rotate their refresh tokens: this start and the session {name} refreshing one login outside the central store can log each other out. Safer: import it as the central login (Import as central login instead).': {
        'en': 'Subscription logins rotate their refresh tokens: this start and the session {name} refreshing one login outside the central store can log each other out. Safer: import it as the central login (Import as central login instead).',
        'de': 'Abo-Anmeldungen rotieren ihre Refresh-Tokens: Erneuern dieser Start und die Sitzung {name} eine Anmeldung außerhalb des zentralen Speichers, können sie sich gegenseitig abmelden. Sicherer: sie als zentrale Anmeldung übernehmen (Stattdessen als zentrale Anmeldung übernehmen).'},
    'Central login (sandbox-ai login)': {
        'en': 'Central login (sandbox-ai login)',
        'de': 'Zentrale Anmeldung (sandbox-ai login)'},
    "This computer's login": {
        'en': "This computer's login",
        'de': 'Die Anmeldung dieses Rechners'},
    'From a session…': {
        'en': 'From a session…',
        'de': 'Aus einer Sitzung…'},
    'Login file…': {
        'en': 'Login file…',
        'de': 'Anmeldedatei…'},
    'No login': {
        'en': 'No login',
        'de': 'Keine Anmeldung'},
    'The login of the session {name} is copied into the sandbox': {
        'en': 'The login of the session {name} is copied into the sandbox',
        'de': 'Die Anmeldung der Sitzung {name} wird in die Sandbox kopiert'},
    'Login from a session: choose the session.': {
        'en': 'Login from a session: choose the session.',
        'de': 'Anmeldung aus einer Sitzung: Wählen Sie die Sitzung.'},
    'The session {name} is neither running nor kept with its HOME: it has no login to give.': {
        'en': 'The session {name} is neither running nor kept with its HOME: it has no login to give.',
        'de': 'Die Sitzung {name} läuft weder, noch ist sie mit ihrem HOME aufbewahrt: Sie hat keine Anmeldung zu geben.'},
    'The session {name} runs {other}: its login is no {agent} login.': {
        'en': 'The session {name} runs {other}: its login is no {agent} login.',
        'de': 'Die Sitzung {name} führt {other} aus: Ihre Anmeldung ist keine {agent}-Anmeldung.'},
    'The session {name} has no usable login: {why}': {
        'en': 'The session {name} has no usable login: {why}',
        'de': 'Die Sitzung {name} hat keine brauchbare Anmeldung: {why}'},
    'login from session {name}': {
        'en': 'login from session {name}',
        'de': 'Anmeldung aus Sitzung {name}'},
    'Import as central login instead': {
        'en': 'Import as central login instead',
        'de': 'Stattdessen als zentrale Anmeldung übernehmen'},
    "Make the session's login the central login of {agent} (asked first), and take the central login for this start": {
        'en': "Make the session's login the central login of {agent} (asked first), and take the central login for this start",
        'de': 'Die Anmeldung der Sitzung zur zentralen Anmeldung von {agent} machen (vorher gefragt) und für diesen Start die zentrale Anmeldung nehmen'},
    'Make the {agent} login of {name} ({account}) the central login{where}? It replaces the central login ({old}) for every {agent} sandbox started from now on.': {
        'en': 'Make the {agent} login of {name} ({account}) the central login{where}? It replaces the central login ({old}) for every {agent} sandbox started from now on.',
        'de': 'Die {agent}-Anmeldung von {name} ({account}) zur zentralen Anmeldung machen{where}? Sie ersetzt die zentrale Anmeldung ({old}) für jede ab jetzt gestartete {agent}-Sandbox.'},
    'Make the {agent} login of {name} ({account}) the central login{where}? Every {agent} sandbox started from now on uses it.': {
        'en': 'Make the {agent} login of {name} ({account}) the central login{where}? Every {agent} sandbox started from now on uses it.',
        'de': 'Die {agent}-Anmeldung von {name} ({account}) zur zentralen Anmeldung machen{where}? Jede ab jetzt gestartete {agent}-Sandbox nutzt sie.'},
    'Login from a session': {
        'en': 'Login from a session',
        'de': 'Anmeldung aus einer Sitzung'},
    'No central {agent} login is stored on this host: sandbox-ai login {agent} (Credentials page, Agent logins) keeps one': {
        'en': 'No central {agent} login is stored on this host: sandbox-ai login {agent} (Credentials page, Agent logins) keeps one',
        'de': 'Auf diesem Host ist keine zentrale {agent}-Anmeldung gespeichert: sandbox-ai login {agent} (Seite Zugangsdaten, Agenten-Anmeldungen) speichert eine'},
    'Login file': {
        'en': 'Login file',
        'de': 'Anmeldedatei'},
    'No session of {agent} with a login on this host': {
        'en': 'No session of {agent} with a login on this host',
        'de': 'Keine Sitzung von {agent} mit Anmeldung auf diesem Host'},
    'Choose a session with a login first.': {
        'en': 'Choose a session with a login first.',
        'de': 'Wählen Sie zuerst eine Sitzung mit Anmeldung.'},
    'Import as central login': {
        'en': 'Import as central login',
        'de': 'Als zentrale Anmeldung übernehmen'},
    'Not imported: {error}': {
        'en': 'Not imported: {error}',
        'de': 'Nicht übernommen: {error}'},
    'Use for a new start': {
        'en': 'Use for a new start',
        'de': 'Für einen neuen Start nutzen'},
    "{host} is not among the Board's hosts.": {
        'en': "{host} is not among the Board's hosts.",
        'de': '{host} ist nicht unter den Hosts des Boards.'},
    'login file {path}': {
        'en': 'login file {path}',
        'de': 'Anmeldedatei {path}'},
    'the automatic login': {
        'en': 'the automatic login',
        'de': 'die automatische Anmeldung'},
    "A central {agent} login is stored: sandboxes get it instead of this computer's own (sandbox-ai login {agent} --logout forgets it)": {
        'en': "A central {agent} login is stored: sandboxes get it instead of this computer's own (sandbox-ai login {agent} --logout forgets it)",
        'de': 'Eine zentrale {agent}-Anmeldung ist gespeichert: Sandboxen bekommen sie statt der eigenen dieses Rechners (sandbox-ai login {agent} --logout vergisst sie)'},
    'HOME in {path}': {
        'en': 'HOME in {path}',
        'de': 'HOME in {path}'},
    'The Board is not there in this window.': {
        'en': 'The Board is not there in this window.',
        'de': 'Das Board ist in diesem Fenster nicht da.'},
    'central login': {
        'en': 'central login',
        'de': 'zentrale Anmeldung'},
    "this computer's login": {
        'en': "this computer's login",
        'de': 'die Anmeldung dieses Rechners'},
    'a login file': {
        'en': 'a login file',
        'de': 'eine Anmeldedatei'},
    'API key': {
        'en': 'API key',
        'de': 'API-Schlüssel'},
    'subscription and API key': {
        'en': 'subscription and API key',
        'de': 'Abonnement und API-Schlüssel'},
    'from session {name}': {
        'en': 'from session {name}',
        'de': 'aus Sitzung {name}'},
    'Account (as the file says)': {
        'en': 'Account (as the file says)',
        'de': 'Konto (laut Datei)'},
    'Organization': {
        'en': 'Organization',
        'de': 'Organisation'},
    'Plan': {
        'en': 'Plan',
        'de': 'Tarif'},
    'Account id': {
        'en': 'Account id',
        'de': 'Konto-ID'},
    'Providers': {
        'en': 'Providers',
        'de': 'Anbieter'},
    'Renewable until': {
        'en': 'Renewable until',
        'de': 'Erneuerbar bis'},
    'Last refresh': {
        'en': 'Last refresh',
        'de': 'Zuletzt erneuert'},
    'Fingerprint': {
        'en': 'Fingerprint',
        'de': 'Fingerabdruck'},
    'The same login as the central one': {
        'en': 'The same login as the central one',
        'de': 'Dieselbe Anmeldung wie die zentrale'},
    'Logins of the sessions': {
        'en': 'Logins of the sessions',
        'de': 'Anmeldungen der Sitzungen'},
    "Show every field of the session's login (no secret)": {
        'en': "Show every field of the session's login (no secret)",
        'de': 'Jedes Feld der Anmeldung der Sitzung zeigen (kein Geheimnis)'},
    'Import as central login…': {
        'en': 'Import as central login…',
        'de': 'Als zentrale Anmeldung übernehmen…'},
    "Make this session's login the central login of its agent (sandbox-ai login AGENT --from-session NAME): every sandbox of that agent started from now on uses it; asked first": {
        'en': "Make this session's login the central login of its agent (sandbox-ai login AGENT --from-session NAME): every sandbox of that agent started from now on uses it; asked first",
        'de': 'Die Anmeldung dieser Sitzung zur zentralen Anmeldung ihres Agenten machen (sandbox-ai login AGENT --from-session NAME): Jede ab jetzt gestartete Sandbox dieses Agenten nutzt sie; vorher gefragt'},
    'Use for a new start…': {
        'en': 'Use for a new start…',
        'de': 'Für einen neuen Start nutzen…'},
    "Open the Board with this session's login for the start (Login from: From a session…; --auth-from-session)": {
        'en': "Open the Board with this session's login for the start (Login from: From a session…; --auth-from-session)",
        'de': 'Das Board mit der Anmeldung dieser Sitzung für den Start öffnen (Anmeldung aus: Aus einer Sitzung…; --auth-from-session)'},
    "Read the sessions' logins again (on the host chosen)": {
        'en': "Read the sessions' logins again (on the host chosen)",
        'de': 'Die Anmeldungen der Sitzungen neu lesen (auf dem gewählten Host)'},
    "Reading the sessions' logins…": {
        'en': "Reading the sessions' logins…",
        'de': 'Die Anmeldungen der Sitzungen werden gelesen…'},
    'Select a session with a login first.': {
        'en': 'Select a session with a login first.',
        'de': 'Wählen Sie zuerst eine Sitzung mit Anmeldung.'},
    'Importing the login of {name}…': {
        'en': 'Importing the login of {name}…',
        'de': 'Die Anmeldung von {name} wird übernommen…'},
    'Login of {name}': {
        'en': 'Login of {name}',
        'de': 'Anmeldung von {name}'},
    "What a session's login file says about its account was written by the agent in that sandbox: shown as the file says, not checked.": {
        'en': "What a session's login file says about its account was written by the agent in that sandbox: shown as the file says, not checked.",
        'de': 'Was die Anmeldedatei einer Sitzung über ihr Konto sagt, schrieb der Agent in dieser Sandbox: gezeigt, wie die Datei es sagt, nicht geprüft.'},
    'Which login each running or kept session uses: where it came from, its account as its file says, and a fingerprint (never a token). Two sessions with the same fingerprint share one login.': {
        'en': 'Which login each running or kept session uses: where it came from, its account as its file says, and a fingerprint (never a token). Two sessions with the same fingerprint share one login.',
        'de': 'Welche Anmeldung jede laufende oder aufbewahrte Sitzung nutzt: woher sie kam, ihr Konto laut Datei und ein Fingerabdruck (nie ein Token). Zwei Sitzungen mit demselben Fingerabdruck teilen eine Anmeldung.'},
    "Could not read the sessions' logins: {error}": {
        'en': "Could not read the sessions' logins: {error}",
        'de': 'Die Anmeldungen der Sitzungen konnten nicht gelesen werden: {error}'},
    '{count} sessions.': {
        'en': '{count} sessions.',
        'de': '{count} Sitzungen.'},
    'No running or kept session of an agent whose login sandbox-ai keeps.': {
        'en': 'No running or kept session of an agent whose login sandbox-ai keeps.',
        'de': 'Keine laufende oder aufbewahrte Sitzung eines Agenten, dessen Anmeldung sandbox-ai speichert.'},
    'It is the central login already.': {
        'en': 'It is the central login already.',
        'de': 'Sie ist schon die zentrale Anmeldung.'},
    'The {agent} login of {name} is the central login now.': {
        'en': 'The {agent} login of {name} is the central login now.',
        'de': 'Die {agent}-Anmeldung von {name} ist jetzt die zentrale Anmeldung.'},
    'Login from a login file: choose the file.': {
        'en': 'Login from a login file: choose the file.',
        'de': 'Anmeldung aus einer Anmeldedatei: Wählen Sie die Datei.'},
    'Type a name for the new folder.': {
        'en': 'Type a name for the new folder.',
        'de': 'Geben Sie einen Namen für den neuen Ordner ein.'},
    "A folder's name has no '/': it is made in the folder listed (go to another folder first to make it there).": {
        'en': "A folder's name has no '/': it is made in the folder listed (go to another folder first to make it there).",
        'de': "Der Name eines Ordners enthält kein '/': Er wird im aufgelisteten Ordner angelegt (gehen Sie zuerst in einen anderen Ordner, um ihn dort anzulegen)."},
    "'.' and '..' are not names of a folder.": {
        'en': "'.' and '..' are not names of a folder.",
        'de': "'.' und '..' sind keine Namen eines Ordners."},
    'A name with control characters (a line break, a tab, NUL) or invisible ones is not made: {name}': {
        'en': 'A name with control characters (a line break, a tab, NUL) or invisible ones is not made: {name}',
        'de': 'Ein Name mit Steuerzeichen (ein Zeilenumbruch, ein Tabulator, NUL) oder unsichtbaren Zeichen wird nicht angelegt: {name}'},
    'That name is too long: at most {limit} bytes, it has {count}.': {
        'en': 'That name is too long: at most {limit} bytes, it has {count}.',
        'de': 'Dieser Name ist zu lang: höchstens {limit} Bytes, er hat {count}.'},
    '{name} already exists in this folder.': {
        'en': '{name} already exists in this folder.',
        'de': '{name} gibt es in diesem Ordner schon.'},
    'Name of the new folder': {
        'en': 'Name of the new folder',
        'de': 'Name des neuen Ordners'},
    'Make the folder on the host': {
        'en': 'Make the folder on the host',
        'de': 'Den Ordner auf dem Host anlegen'},
    'List the folder typed (Enter in the path bar)': {
        'en': 'List the folder typed (Enter in the path bar)',
        'de': 'Den eingetippten Ordner auflisten (Eingabe in der Pfadleiste)'},
    'The folder above ({shortcut})': {
        'en': 'The folder above ({shortcut})',
        'de': 'Der Ordner darüber ({shortcut})'},
    'The home folder on {host} ({shortcut})': {
        'en': 'The home folder on {host} ({shortcut})',
        'de': 'Der Home-Ordner auf {host} ({shortcut})'},
    'A new folder in the folder listed ({shortcut})': {
        'en': 'A new folder in the folder listed ({shortcut})',
        'de': 'Ein neuer Ordner im aufgelisteten Ordner ({shortcut})'},
    'Creating the folder {name} in {path}…': {
        'en': 'Creating the folder {name} in {path}…',
        'de': 'Der Ordner {name} wird in {path} angelegt…'},
    'Name of the new folder in {folder} on {host}:': {
        'en': 'Name of the new folder in {folder} on {host}:',
        'de': 'Name des neuen Ordners in {folder} auf {host}:'},
    'Folder {name} created in {path} on {host}.': {
        'en': 'Folder {name} created in {path} on {host}.',
        'de': 'Ordner {name} in {path} auf {host} angelegt.'},
    'Not connected to {host}: list one of its folders first, then make the new folder.': {
        'en': 'Not connected to {host}: list one of its folders first, then make the new folder.',
        'de': 'Nicht mit {host} verbunden: Lassen Sie zuerst einen seiner Ordner auflisten, dann legen Sie den neuen Ordner an.'},
    'up to date ({installed})': {
        'en': 'up to date ({installed})',
        'de': 'aktuell ({installed})'},
    'off - nothing is checked unless asked': {
        'en': 'off - nothing is checked unless asked',
        'de': 'off - nichts wird geprüft, außer auf Wunsch'},
    'notify - a newer signed release is announced (the default)': {
        'en': 'notify - a newer signed release is announced (the default)',
        'de': 'notify - ein neueres signiertes Release wird gemeldet (die Voreinstellung)'},
    'download - also downloaded and checked; installed when you say': {
        'en': 'download - also downloaded and checked; installed when you say',
        'de': 'download - auch heruntergeladen und geprüft; installiert, wenn Sie es sagen'},
    'auto - also installed in its window while nothing runs': {
        'en': 'auto - also installed in its window while nothing runs',
        'de': 'auto - auch installiert, in seinem Zeitfenster, solange nichts läuft'},
    'not checked yet': {
        'en': 'not checked yet',
        'de': 'noch nicht geprüft'},
    '{available} is available (installed: {installed}), signed by a trusted key': {
        'en': '{available} is available (installed: {installed}), signed by a trusted key',
        'de': '{available} ist verfügbar (installiert: {installed}), signiert von einem vertrauten Schlüssel'},
    '{available} is there, but not signed by a trusted key: not offered': {
        'en': '{available} is there, but not signed by a trusted key: not offered',
        'de': '{available} ist da, aber nicht von einem vertrauten Schlüssel signiert: nicht angeboten'},
    'Update mode': {
        'en': 'Update mode',
        'de': 'Update-Modus'},
    'Window of mode auto': {
        'en': 'Window of mode auto',
        'de': 'Zeitfenster des Modus auto'},
    'Set…': {
        'en': 'Set…',
        'de': 'Setzen…'},
    'Check now': {
        'en': 'Check now',
        'de': 'Jetzt prüfen'},
    'Install now…': {
        'en': 'Install now…',
        'de': 'Jetzt installieren…'},
    'Roll back…': {
        'en': 'Roll back…',
        'de': 'Zurückrollen…'},
    'Saved.': {
        'en': 'Saved.',
        'de': 'Gespeichert.'},
    'These run now: {list}. They go on with the version they started with; the change applies to what starts afterwards. Go ahead?': {
        'en': 'These run now: {list}. They go on with the version they started with; the change applies to what starts afterwards. Go ahead?',
        'de': 'Jetzt laufen: {list}. Sie laufen mit der Version weiter, mit der sie gestartet sind; die Änderung gilt für das, was danach startet. Fortfahren?'},
    'auto installs only in this window, local time (HH:MM-HH:MM; HH:MM alone: that hour)': {
        'en': 'auto installs only in this window, local time (HH:MM-HH:MM; HH:MM alone: that hour)',
        'de': 'auto installiert nur in diesem Zeitfenster, Ortszeit (HH:MM-HH:MM; HH:MM allein: diese Stunde)'},
    'This sandbox-ai has no update mode yet (0.1.122 or later): update it.': {
        'en': 'This sandbox-ai has no update mode yet (0.1.122 or later): update it.',
        'de': 'Dieses sandbox-ai hat noch keinen Update-Modus (ab 0.1.122): Aktualisieren Sie es.'},
    'Could not read the update mode: {error}': {
        'en': 'Could not read the update mode: {error}',
        'de': 'Der Update-Modus ließ sich nicht lesen: {error}'},
    'Last check: {when}: {result}': {
        'en': 'Last check: {when}: {result}',
        'de': 'Letzte Prüfung: {when}: {result}'},
    'Nothing is checked unless asked; the update timer is removed.': {
        'en': 'Nothing is checked unless asked; the update timer is removed.',
        'de': 'Nichts wird geprüft, außer auf Wunsch; der Update-Timer wird entfernt.'},
    'A check once a day; a newer signed release is announced.': {
        'en': 'A check once a day; a newer signed release is announced.',
        'de': 'Einmal am Tag eine Prüfung; ein neueres signiertes Release wird gemeldet.'},
    'A check once a day; a newer signed release is also downloaded and checked, and installed when you say.': {
        'en': 'A check once a day; a newer signed release is also downloaded and checked, and installed when you say.',
        'de': 'Einmal am Tag eine Prüfung; ein neueres signiertes Release wird auch heruntergeladen und geprüft und installiert, wenn Sie es sagen.'},
    'A check once a day; a newer signed release is also installed in the window {window} while nothing of this installation runs.': {
        'en': 'A check once a day; a newer signed release is also installed in the window {window} while nothing of this installation runs.',
        'de': 'Einmal am Tag eine Prüfung; ein neueres signiertes Release wird auch installiert, im Zeitfenster {window}, solange nichts dieser Installation läuft.'},
    'Set': {
        'en': 'Set',
        'de': 'Setzen'},
    'Checked.': {
        'en': 'Checked.',
        'de': 'Geprüft.'},
    'Install now': {
        'en': 'Install now',
        'de': 'Jetzt installieren'},
    'Install sandbox-ai {version} now (downloaded and checked; it is checked once more)? A running app or sandbox goes on with the version it started with.': {
        'en': 'Install sandbox-ai {version} now (downloaded and checked; it is checked once more)? A running app or sandbox goes on with the version it started with.',
        'de': 'sandbox-ai {version} jetzt installieren (heruntergeladen und geprüft; es wird noch einmal geprüft)? Eine laufende App oder Sandbox läuft mit der Version weiter, mit der sie gestartet ist.'},
    'Roll back': {
        'en': 'Roll back',
        'de': 'Zurückrollen'},
    'Go ahead': {
        'en': 'Go ahead',
        'de': 'Fortfahren'},
    'Mode {mode}': {
        'en': 'Mode {mode}',
        'de': 'Modus {mode}'},
    'Next check: none (mode off)': {
        'en': 'Next check: none (mode off)',
        'de': 'Nächste Prüfung: keine (Modus off)'},
    'Next check: after {when}': {
        'en': 'Next check: after {when}',
        'de': 'Nächste Prüfung: nach {when}'},
    'Downloaded and checked: {version} (Install now… installs it)': {
        'en': 'Downloaded and checked: {version} (Install now… installs it)',
        'de': 'Heruntergeladen und geprüft: {version} (Jetzt installieren… installiert es)'},
    'Last change: {old} → {new} at {when}': {
        'en': 'Last change: {old} → {new} at {when}',
        'de': 'Letzte Änderung: {old} → {new} um {when}'},
    'This copy updates with: {command}': {
        'en': 'This copy updates with: {command}',
        'de': 'Diese Kopie wird so aktualisiert: {command}'},
    'Back to {version}, the version kept before': {
        'en': 'Back to {version}, the version kept before',
        'de': 'Zurück zu {version}, der zuvor behaltenen Version'},
    'Download sandbox-ai {version} now, check it (SHA256SUMS and its signature by a trusted key) and install it? The version before is kept for Roll back…; a running app or sandbox goes on with the version it started with.': {
        'en': 'Download sandbox-ai {version} now, check it (SHA256SUMS and its signature by a trusted key) and install it? The version before is kept for Roll back…; a running app or sandbox goes on with the version it started with.',
        'de': 'sandbox-ai {version} jetzt herunterladen, prüfen (SHA256SUMS und deren Signatur durch einen vertrauten Schlüssel) und installieren? Die vorige Version bleibt für Zurückrollen… erhalten; eine laufende App oder Sandbox läuft mit der Version weiter, mit der sie gestartet wurde.'},
    'This copy does not replace itself: {command}': {
        'en': 'This copy does not replace itself: {command}',
        'de': 'Diese Kopie ersetzt sich nicht selbst: {command}'},
    'This copy does not replace itself: {why}': {
        'en': 'This copy does not replace itself: {why}',
        'de': 'Diese Kopie ersetzt sich nicht selbst: {why}'},
    'Downloading, checking and installing…': {
        'en': 'Downloading, checking and installing…',
        'de': 'Wird heruntergeladen, geprüft und installiert…'},
    "Update in a terminal (sandbox-ai update): the release's file for this copy, checked against SHA256SUMS and its signature, replaces {path}; the version before is kept": {
        'en': "Update in a terminal (sandbox-ai update): the release's file for this copy, checked against SHA256SUMS and its signature, replaces {path}; the version before is kept",
        'de': 'In einem Terminal aktualisieren (sandbox-ai update): Die Datei des Releases für diese Kopie ersetzt nach der Prüfung gegen SHA256SUMS und deren Signatur {path}; die vorige Version bleibt erhalten'},
    'No other version is kept': {
        'en': 'No other version is kept',
        'de': 'Keine andere Version ist aufbewahrt'},
    'Go back to sandbox-ai {version} (the version kept before)? From then on, the update modes download and auto skip the version you leave.': {
        'en': 'Go back to sandbox-ai {version} (the version kept before)? From then on, the update modes download and auto skip the version you leave.',
        'de': 'Zu sandbox-ai {version} zurückgehen (der zuvor behaltenen Version)? Die Update-Modi download und auto überspringen von da an die Version, die Sie verlassen.'},
    'Set the update mode to {mode}?': {
        'en': 'Set the update mode to {mode}?',
        'de': 'Den Update-Modus auf {mode} setzen?'},
    '(the default)': {
        'en': '(the default)',
        'de': '(die Voreinstellung)'},
    'Failed.': {
        'en': 'Failed.',
        'de': 'Fehlgeschlagen.'},
    'updates: {mode}': {
        'en': 'updates: {mode}',
        'de': 'Updates: {mode}'},
    'Update mode…': {
        'en': 'Update mode…',
        'de': 'Update-Modus…'},
    "What the host's sandbox-ai does by itself: off, notify (announce a newer signed release), download (also fetch and check it), auto (also install it in its window while nothing runs) - sandbox-ai update mode there": {
        'en': "What the host's sandbox-ai does by itself: off, notify (announce a newer signed release), download (also fetch and check it), auto (also install it in its window while nothing runs) - sandbox-ai update mode there",
        'de': 'Was das sandbox-ai des Hosts von selbst tut: off, notify (ein neueres signiertes Release melden), download (es auch herunterladen und prüfen), auto (es auch installieren, in seinem Zeitfenster, solange nichts läuft) - sandbox-ai update mode dort'},
    "Set the host's update mode": {
        'en': "Set the host's update mode",
        'de': 'Den Update-Modus des Hosts setzen'},
    'Update mode of {host}': {
        'en': 'Update mode of {host}',
        'de': 'Update-Modus von {host}'},
    '{host}: update mode {mode}': {
        'en': '{host}: update mode {mode}',
        'de': '{host}: Update-Modus {mode}'},
    "Set the update mode to {mode}? What the sandbox-ai there does by itself follows it (a timer as that host's user).": {
        'en': "Set the update mode to {mode}? What the sandbox-ai there does by itself follows it (a timer as that host's user).",
        'de': 'Den Update-Modus auf {mode} setzen? Was das sandbox-ai dort von selbst tut, folgt ihm (ein Timer als Benutzer dieses Hosts).'},
    'Update checks are off (Settings › Updates).': {
        'en': 'Update checks are off (Settings › Updates).',
        'de': 'Update-Prüfungen sind aus (Einstellungen › Updates).'},
    'No update information: {why}': {
        'en': 'No update information: {why}',
        'de': 'Keine Update-Information: {why}'},
    'its signature is BAD': {
        'en': 'its signature is BAD',
        'de': 'seine Signatur ist UNGÜLTIG'},
    'it is not signed': {
        'en': 'it is not signed',
        'de': 'es ist nicht signiert'},
    'it is not signed by a trusted key': {
        'en': 'it is not signed by a trusted key',
        'de': 'es ist nicht von einem vertrauten Schlüssel signiert'},
    'sandbox-ai {available} is there, but {why}: not offered': {
        'en': 'sandbox-ai {available} is there, but {why}: not offered',
        'de': 'sandbox-ai {available} ist da, aber {why}: nicht angeboten'},
    'Each update must be signed by a release key this copy trusts; update --check shows the details.': {
        'en': 'Each update must be signed by a release key this copy trusts; update --check shows the details.',
        'de': ('Jedes Update muss von einem Release-Schlüssel signiert sein, dem diese Kopie vertraut; update -'
              '-check zeigt die Einzelheiten.')},
    'sandbox-ai {available} is available': {
        'en': 'sandbox-ai {available} is available',
        'de': 'sandbox-ai {available} ist verfügbar'},
    'installed: {installed}; Update now… in the status line installs it, signed and checked': {
        'en': 'installed: {installed}; Update now… in the status line installs it, signed and checked',
        'de': ('installiert: {installed}; Jetzt aktualisieren… in der Statuszeile installiert es, signiert und '
              'geprüft')},
    'installed: {installed}; {way}': {
        'en': 'installed: {installed}; {way}',
        'de': 'installiert: {installed}; {way}'},
    'see Settings › Updates': {
        'en': 'see Settings › Updates',
        'de': 'siehe Einstellungen › Updates'},
    '{available} is there, but its signature is BAD: not offered': {
        'en': '{available} is there, but its signature is BAD: not offered',
        'de': '{available} ist da, aber seine Signatur ist UNGÜLTIG: nicht angeboten'},
    '{available} is there, but it is not signed (no SHA256SUMS.sig): not offered': {
        'en': '{available} is there, but it is not signed (no SHA256SUMS.sig): not offered',
        'de': '{available} ist da, aber nicht signiert (keine SHA256SUMS.sig): nicht angeboten'},
    'sandbox-ai {installed} is newer than the newest release {available}: nothing to update': {
        'en': 'sandbox-ai {installed} is newer than the newest release {available}: nothing to update',
        'de': 'sandbox-ai {installed} ist neuer als das neueste Release {available}: nichts zu aktualisieren'},
    '{installed} is newer than the newest release {available}: nothing to update': {
        'en': '{installed} is newer than the newest release {available}: nothing to update',
        'de': '{installed} ist neuer als das neueste Release {available}: nichts zu aktualisieren'},
    'Back to {version} only as root: sudo sandbox-ai update --rollback': {
        'en': 'Back to {version} only as root: sudo sandbox-ai update --rollback',
        'de': 'Zurück zu {version} nur als root: sudo sandbox-ai update --rollback'},
    'up to date ({installed}; the newest release is {available})': {
        'en': 'up to date ({installed}; the newest release is {available})',
        'de': 'aktuell ({installed}; das neueste Release ist {available})'},
    "What the agents on this machine set up themselves - skills, commands, subagents, memory and instructions files; their hooks, plugins and MCP servers are only shown. Select parts (Ctrl, Shift for several) to import them into a kit of yours or a project's memory.": {
        'en': "What the agents on this machine set up themselves - skills, commands, subagents, memory and instructions files; their hooks, plugins and MCP servers are only shown. Select parts (Ctrl, Shift for several) to import them into a kit of yours or a project's memory.",
        'de': 'Was die Agenten auf diesem Rechner selbst eingerichtet haben - Skills, Befehle, Subagenten, Gedächtnis- und Anweisungsdateien; ihre Hooks, Plugins und MCP-Server werden nur angezeigt. Wählen Sie Teile aus (Strg, Umschalt für mehrere), um sie in ein eigenes Kit oder ins Gedächtnis eines Projekts zu importieren.'},
    'Memory and instructions files may hold private notes.': {
        'en': 'Memory and instructions files may hold private notes.',
        'de': 'Gedächtnis- und Anweisungsdateien können private Notizen enthalten.'},
    "Show explanations (the info texts below forms and tables, the pages' intro lines)": {
        'en': "Show explanations (the info texts below forms and tables, the pages' intro lines)",
        'de': 'Erklärungen anzeigen (die Infotexte unter Formularen und Tabellen, die Einleitungen der Seiten)'},
    'Details of the question': {
        'en': 'Details of the question',
        'de': 'Details der Frage'},
    "Why it is asked, a call's arguments in full and what the run's log knows of it; it opens by itself where a question needs it to be answered safely": {
        'en': "Why it is asked, a call's arguments in full and what the run's log knows of it; it opens by itself where a question needs it to be answered safely",
        'de': 'Warum gefragt wird, die Argumente eines Aufrufs vollständig und was das Protokoll des Laufs darüber weiß; öffnet sich von selbst, wo eine Frage es braucht, um sicher beantwortet zu werden'},
    'GitHub writes that outlive a revoked token: keys, webhooks, workflow files, Actions secrets, collaborators': {
        'en': 'GitHub writes that outlive a revoked token: keys, webhooks, workflow files, Actions secrets, collaborators',
        'de': 'GitHub-Schreibzugriffe, die ein widerrufenes Token überdauern: Schlüssel, Webhooks, Workflow-Dateien, Actions-Secrets, Mitarbeiter'},
    'Destructive shell commands: rm -rf outside /tmp, force pushes, hard resets, DROP TABLE, terraform destroy': {
        'en': 'Destructive shell commands: rm -rf outside /tmp, force pushes, hard resets, DROP TABLE, terraform destroy',
        'de': 'Zerstörende Shell-Befehle: rm -rf außerhalb von /tmp, Force-Pushes, harte Resets, DROP TABLE, terraform destroy'},
    'A credential in any argument of an MCP tool call': {
        'en': 'A credential in any argument of an MCP tool call',
        'de': 'Zugangsdaten in einem Argument eines MCP-Werkzeugaufrufs'},
    'The agent reading .env files, keys and cloud credentials': {
        'en': 'The agent reading .env files, keys and cloud credentials',
        'de': 'Der Agent liest .env-Dateien, Schlüssel und Cloud-Zugangsdaten'},
    'Ready-made…': {
        'en': 'Ready-made…',
        'de': 'Fertige…'},
    "Add one of sandbox-ai's own rulesets (--rules builtin:NAME): each of its rules asks, with its reason": {
        'en': "Add one of sandbox-ai's own rulesets (--rules builtin:NAME): each of its rules asks, with its reason",
        'de': 'Eines der Regelwerke von sandbox-ai hinzufügen (--rules builtin:NAME): jede seiner Regeln fragt, mit ihrem Grund'},
    'Added {value}: every rule of it asks, with its reason (sandbox-ai rules builtin {name} shows it).': {
        'en': 'Added {value}: every rule of it asks, with its reason (sandbox-ai rules builtin {name} shows it).',
        'de': '{value} hinzugefügt: jede seiner Regeln fragt, mit ihrem Grund (sandbox-ai rules builtin {name} zeigt es).'},
    '.env, *.pem — one glob per line: an empty read-only file is mounted over each workspace file it matches': {
        'en': '.env, *.pem — one glob per line: an empty read-only file is mounted over each workspace file it matches',
        'de': '.env, *.pem — ein Muster pro Zeile: über jede Datei eines Arbeitsordners, die es trifft, wird eine leere schreibgeschützte Datei eingebunden'},
    'Suggested': {
        'en': 'Suggested',
        'de': 'Vorschläge'},
    'Add the usual secret files: {globs}': {
        'en': 'Add the usual secret files: {globs}',
        'de': 'Die üblichen Geheimnis-Dateien hinzufügen: {globs}'},
    'What happens when the agent wants more than its options allow: you are asked, or it is refused. Rulesets decide each request and MCP tool call; hidden files (.env ...) stay invisible to the agent': {
        'en': 'What happens when the agent wants more than its options allow: you are asked, or it is refused. Rulesets decide each request and MCP tool call; hidden files (.env ...) stay invisible to the agent',
        'de': 'Was geschieht, wenn der Agent mehr will, als seine Optionen erlauben: Sie werden gefragt, oder es wird abgelehnt. Regelwerke entscheiden jede Anfrage und jeden MCP-Werkzeugaufruf; verborgene Dateien (.env ...) bleiben für den Agenten unsichtbar'},
    '{count} hidden-text finding(s)': {
        'en': '{count} hidden-text finding(s)',
        'de': '{count} Funde verborgenen Texts'},
    'hidden-text finding {file}:{line} ({rule}): {text}': {
        'en': 'hidden-text finding {file}:{line} ({rule}): {text}',
        'de': 'Fund verborgenen Texts {file}:{line} ({rule}): {text}'},
    'Also the parts with hidden text, or not checked whole yet ({count})': {
        'en': 'Also the parts with hidden text, or not checked whole yet ({count})',
        'de': 'Auch die Teile mit verborgenem Text, oder noch nicht ganz geprüfte ({count})'},
    'Invisible or bidirectional characters and instructions aimed at the model can steer every sandbox that uses the kit without you seeing it; look at the preview first (escapes show what is hidden)': {
        'en': 'Invisible or bidirectional characters and instructions aimed at the model can steer every sandbox that uses the kit without you seeing it; look at the preview first (escapes show what is hidden)',
        'de': 'Unsichtbare oder bidirektionale Zeichen und Anweisungen an das Modell können jede Sandbox lenken, die das Kit nutzt, ohne dass Sie es sehen; sehen Sie sich zuerst die Vorschau an (Escapes zeigen, was verborgen ist)'},
    'hidden text in what the agent reads': {
        'en': 'hidden text in what the agent reads',
        'de': 'verborgener Text in dem, was der Agent liest'},
    'the agent changed a file your host runs or trusts': {
        'en': 'the agent changed a file your host runs or trusts',
        'de': 'der Agent hat eine Datei geändert, die Ihr Host ausführt oder der er vertraut'},
    'hidden text found {count} times in the last minute ({target})': {
        'en': 'hidden text found {count} times in the last minute ({target})',
        'de': 'verborgener Text {count}-mal in der letzten Minute gefunden ({target})'},
    '{count} workspace reviews with changes in the last minute ({target})': {
        'en': '{count} workspace reviews with changes in the last minute ({target})',
        'de': '{count} Durchsichten der Arbeitsordner mit Änderungen in der letzten Minute ({target})'},
    'Take out of a running sandbox': {
        'en': 'Take out of a running sandbox',
        'de': 'Aus laufender Sandbox herausnehmen'},
    'Give the plugin {what} to {start} now, while it runs? It is installed into the plugin store if needed; its code runs as the agent, its hooks only once approved.': {
        'en': 'Give the plugin {what} to {start} now, while it runs? It is installed into the plugin store if needed; its code runs as the agent, its hooks only once approved.',
        'de': '{start} das Plugin {what} jetzt geben, während er läuft? Es wird bei Bedarf in den Plugin-Speicher installiert; sein Code läuft als der Agent, seine Hooks erst nach Ihrer Freigabe.'},
    "Give {what} to {start} now, while it runs? Its agent gets it read-only at once; a kit's hooks are not given.": {
        'en': "Give {what} to {start} now, while it runs? Its agent gets it read-only at once; a kit's hooks are not given.",
        'de': '{start} jetzt {what} geben, während er läuft? Sein Agent bekommt es sofort, nur lesbar; die Hooks eines Kits werden nicht gegeben.'},
    'Running start': {
        'en': 'Running start',
        'de': 'Laufender Start'},
    'Which': {
        'en': 'Which',
        'de': 'Welches'},
    "a kit's name, a path on that host, or NAME@MARKETPLACE": {
        'en': "a kit's name, a path on that host, or NAME@MARKETPLACE",
        'de': 'der Name eines Kits, ein Pfad auf diesem Host oder NAME@MARKETPLACE'},
    'A folder or file of this machine': {
        'en': 'A folder or file of this machine',
        'de': 'Ein Ordner oder eine Datei dieses Rechners'},
    'Also for its later starts': {
        'en': 'Also for its later starts',
        'de': 'Auch für seine späteren Starts'},
    "A kit: --kit KIT in the start's options; a skill, command, subagent or plugin: into the kit start-NAME of yours, which the start then names (--keep)": {
        'en': "A kit: --kit KIT in the start's options; a skill, command, subagent or plugin: into the kit start-NAME of yours, which the start then names (--keep)",
        'de': 'Ein Kit: --kit KIT in den Optionen des Starts; ein Skill, Befehl, Subagent oder Plugin: in Ihr Kit start-NAME, das der Start dann nennt (--keep)'},
    'Reading the running starts…': {
        'en': 'Reading the running starts…',
        'de': 'Die laufenden Starts werden gelesen…'},
    'Give it now': {
        'en': 'Give it now',
        'de': 'Jetzt geben'},
    'Take it out': {
        'en': 'Take it out',
        'de': 'Herausnehmen'},
    'Not done: {reason}': {
        'en': 'Not done: {reason}',
        'de': 'Nicht ausgeführt: {reason}'},
    'Start the agent again': {
        'en': 'Start the agent again',
        'de': 'Den Agenten neu starten'},
    'The agent was not started again: {reason}': {
        'en': 'The agent was not started again: {reason}',
        'de': 'Der Agent wurde nicht neu gestartet: {reason}'},
    'The agent was started again.': {
        'en': 'The agent was started again.',
        'de': 'Der Agent wurde neu gestartet.'},
    'The running starts of this machine, or of a host (over SSH)': {
        'en': 'The running starts of this machine, or of a host (over SSH)',
        'de': 'Die laufenden Starts dieses Rechners oder eines Hosts (über SSH)'},
    "Given to its agent now, read-only, with the checks of a start (a kit's hooks are not given while it runs). The answer says whether the agent sees it by itself, after a command or after a restart.": {
        'en': "Given to its agent now, read-only, with the checks of a start (a kit's hooks are not given while it runs). The answer says whether the agent sees it by itself, after a command or after a restart.",
        'de': 'Seinem Agenten jetzt gegeben, nur lesbar, mit den Prüfungen eines Starts (die Hooks eines Kits werden nicht gegeben, während er läuft). Die Antwort sagt, ob der Agent es von selbst sieht, nach einem Befehl oder nach einem Neustart.'},
    'Skill folder': {
        'en': 'Skill folder',
        'de': 'Skill-Ordner'},
    'The running starts could not be read: {error}': {
        'en': 'The running starts could not be read: {error}',
        'de': 'Die laufenden Starts konnten nicht gelesen werden: {error}'},
    'No kept start runs there now.': {
        'en': 'No kept start runs there now.',
        'de': 'Dort läuft gerade kein aufbewahrter Start.'},
    'Take {what} out of {start} now? A part of a kit that is kept for its later starts asks you next whether that is for this run only.': {
        'en': 'Take {what} out of {start} now? A part of a kit that is kept for its later starts asks you next whether that is for this run only.',
        'de': '{what} jetzt aus {start} herausnehmen? Bei einem Teil eines Kits, das für die späteren Starts behalten wird, fragt Sie das Programm danach, ob das nur für diesen Lauf gelten soll.'},
    '{what} is one part of a kit that is kept for the later starts of {start}: taken out of this run only, it comes back at the next start.\n\nTake it out only in this run, or remove the whole kit also from the later starts?': {
        'en': '{what} is one part of a kit that is kept for the later starts of {start}: taken out of this run only, it comes back at the next start.\n\nTake it out only in this run, or remove the whole kit also from the later starts?',
        'de': '{what} ist ein Teil eines Kits, das für die späteren Starts von {start} behalten wird: nur aus diesem Lauf herausgenommen, kommt es beim nächsten Start wieder.\n\nNur in diesem Lauf herausnehmen, oder das ganze Kit auch aus den späteren Starts entfernen?'},
    'Only in this run': {
        'en': 'Only in this run',
        'de': 'Nur in diesem Lauf'},
    'Remove the whole kit also from later starts': {
        'en': 'Remove the whole kit also from later starts',
        'de': 'Das ganze Kit auch aus späteren Starts entfernen'},
    'Start the agent again inside its sandbox now? What it does now ends; its conversation continues, the sandbox, its network and MCP servers stay.': {
        'en': 'Start the agent again inside its sandbox now? What it does now ends; its conversation continues, the sandbox, its network and MCP servers stay.',
        'de': 'Den Agenten jetzt in seiner Sandbox neu starten? Was er gerade tut, endet; sein Gespräch geht weiter, die Sandbox, ihr Netzwerk und ihre MCP-Server bleiben.'},
    'Give the selected kit (or the skill or plugin selected in What it brings) to a running sandbox, read-only; the agent sees it at once, after a command or once started again (sandbox-ai kits attach, plugins attach)': {
        'en': 'Give the selected kit (or the skill or plugin selected in What it brings) to a running sandbox, read-only; the agent sees it at once, after a command or once started again (sandbox-ai kits attach, plugins attach)',
        'de': 'Das gewählte Kit (oder den in Was es mitbringt gewählten Skill oder das Plugin) einer laufenden Sandbox geben, nur lesbar; der Agent sieht es sofort, nach einem Befehl oder nach seinem Neustart (sandbox-ai kits attach, plugins attach)'},
    'Select a kit, or a skill or plugin in What it brings, first.': {
        'en': 'Select a kit, or a skill or plugin in What it brings, first.',
        'de': 'Wählen Sie zuerst ein Kit, oder einen Skill oder ein Plugin in Was es mitbringt.'},
    'Variable (given during the run)': {
        'en': 'Variable (given during the run)',
        'de': 'Variable (während des Laufs gegeben)'},
    'given with secrets give --env: the agent can read it': {
        'en': 'given with secrets give --env: the agent can read it',
        'de': 'mit secrets give --env gegeben: der Agent kann sie lesen'},
    'until it ends (new shells only)': {
        'en': 'until it ends (new shells only)',
        'de': 'bis er endet (nur neue Shells)'},
    'Remove skills/plugins': {
        'en': 'Remove skills/plugins',
        'de': 'Skills/Plugins entfernen'},
    'What was given: a skill, command or subagent (its name), a kit, or a plugin as NAME@MARKETPLACE': {
        'en': 'What was given: a skill, command or subagent (its name), a kit, or a plugin as NAME@MARKETPLACE',
        'de': 'Was gegeben wurde: ein Skill, Befehl oder Subagent (sein Name), ein Kit oder ein Plugin als NAME@MARKETPLACE'},
    'Add skills/plugins…': {
        'en': 'Add skills/plugins…',
        'de': 'Skills/Plugins hinzufügen…'},
    'Give the selected running start a kit, a skill, a command, a subagent or a plugin now, read-only (sandbox-ai kits attach, plugins attach)': {
        'en': 'Give the selected running start a kit, a skill, a command, a subagent or a plugin now, read-only (sandbox-ai kits attach, plugins attach)',
        'de': 'Dem gewählten laufenden Start jetzt ein Kit, einen Skill, einen Befehl, einen Subagenten oder ein Plugin geben, nur lesbar (sandbox-ai kits attach, plugins attach)'},
    'Remove skills/plugins…': {
        'en': 'Remove skills/plugins…',
        'de': 'Skills/Plugins entfernen…'},
    'Take what Add skills/plugins… gave the selected start out again (sandbox-ai kits detach, plugins detach)': {
        'en': 'Take what Add skills/plugins… gave the selected start out again (sandbox-ai kits detach, plugins detach)',
        'de': 'Was Skills/Plugins hinzufügen… dem gewählten Start gab, wieder herausnehmen (sandbox-ai kits detach, plugins detach)'},
    'A kit': {
        'en': 'A kit',
        'de': 'Ein Kit'},
    'A skill folder': {
        'en': 'A skill folder',
        'de': 'Ein Skill-Ordner'},
    'A command file': {
        'en': 'A command file',
        'de': 'Eine Befehlsdatei'},
    'A subagent file': {
        'en': 'A subagent file',
        'de': 'Eine Subagenten-Datei'},
    'A plugin (NAME@MARKETPLACE)': {
        'en': 'A plugin (NAME@MARKETPLACE)',
        'de': 'Ein Plugin (NAME@MARKETPLACE)'},
    'It holds text its agent would read that may hide instructions from you:\n\n{findings}\n\nGive it anyway?': {
        'en': 'It holds text its agent would read that may hide instructions from you:\n\n{findings}\n\nGive it anyway?',
        'de': 'Es enthält Text, den sein Agent liest und der Anweisungen vor Ihnen verbergen kann:\n\n{findings}\n\nTrotzdem geben?'},
    'Give it anyway': {
        'en': 'Give it anyway',
        'de': 'Trotzdem geben'},
    # the Activity page's Workspace review and MCP tool pins tabs (trust_views.py)
    'decision|kept': {
        'en': 'decision|kept',
        'de': 'behalten'},
    'restored': {
        'en': 'restored',
        'de': 'wiederhergestellt'},
    'Why it matters': {
        'en': 'Why it matters',
        'de': 'Warum es zählt'},
    'Decision': {
        'en': 'Decision',
        'de': 'Entscheidung'},
    'Tools': {
        'en': 'Tools',
        'de': 'Werkzeuge'},
    'Pinned': {
        'en': 'Pinned',
        'de': 'Festgehalten'},
    'How': {
        'en': 'How',
        'de': 'Wie'},
    'Last seen': {
        'en': 'Last seen',
        'de': 'Zuletzt gesehen'},
    'gone': {
        'en': 'gone',
        'de': 'weg'},
    '{time}: as pinned': {
        'en': '{time}: as pinned',
        'de': '{time}: wie festgehalten'},
    'open (Keep only)': {
        'en': 'open (Keep only)',
        'de': 'offen (nur Behalten)'},
    'not seen since it was pinned': {
        'en': 'not seen since it was pinned',
        'de': 'seit dem Festhalten nicht gesehen'},
    '{time}: {count} differ': {
        'en': '{time}: {count} differ',
        'de': '{time}: {count} abweichend'},
    'Pinned before 0.1.133, without its project: use sandbox-ai mcp tools NAME --project DIR': {
        'en': 'Pinned before 0.1.133, without its project: use sandbox-ai mcp tools NAME --project DIR',
        'de': 'Vor 0.1.133 festgehalten, ohne sein Projekt: Verwenden Sie sandbox-ai mcp tools NAME --project DIR'},
    "Restore: not possible here - {why}; the start's checkpoint may have it (Sessions › Checkpoints…)": {
        'en': "Restore: not possible here - {why}; the start's checkpoint may have it (Sessions › Checkpoints…)",
        'de': 'Wiederherstellen: hier nicht möglich - {why}; der Sicherungspunkt des Starts hat sie vielleicht (Sitzungen › Sicherungspunkte…)'},
    'Only open ones': {
        'en': 'Only open ones',
        'de': 'Nur offene'},
    'Only the changes nobody kept or restored yet': {
        'en': 'Only the changes nobody kept or restored yet',
        'de': 'Nur die Änderungen, die noch niemand behalten oder wiederhergestellt hat'},
    'Workspace review': {
        'en': 'Workspace review',
        'de': 'Arbeitsordner-Prüfung'},
    'Choose a change to see its diff and what the hidden-text checker found.': {
        'en': 'Choose a change to see its diff and what the hidden-text checker found.',
        'de': 'Wählen Sie eine Änderung, um ihren Diff und die Funde der Prüfung auf verborgenen Text zu sehen.'},
    'Record that this change is wanted (nothing is written)': {
        'en': 'Record that this change is wanted (nothing is written)',
        'de': 'Festhalten, dass diese Änderung gewollt ist (nichts wird geschrieben)'},
    'Put the file back as it was at the start of the run (asked first)': {
        'en': 'Put the file back as it was at the start of the run (asked first)',
        'de': 'Die Datei so zurückholen, wie sie beim Start des Laufs war (wird vorher gefragt)'},
    'Reading the workspace reviews…': {
        'en': 'Reading the workspace reviews…',
        'de': 'Die Arbeitsordner-Prüfungen werden gelesen…'},
    'Decided already: {decision}': {
        'en': 'Decided already: {decision}',
        'de': 'Schon entschieden: {decision}'},
    '{path} was added by the agent: restoring removes it.': {
        'en': '{path} was added by the agent: restoring removes it.',
        'de': '{path} hat der Agent angelegt: Wiederherstellen entfernt sie.'},
    '{path} is put back as it was at the start of run {run}; what the agent wrote there is replaced.': {
        'en': '{path} is put back as it was at the start of run {run}; what the agent wrote there is replaced.',
        'de': '{path} wird so zurückgeholt, wie sie beim Start des Laufs {run} war; was der Agent dort schrieb, wird ersetzt.'},
    'The list seen last differs from the pin:': {
        'en': 'The list seen last differs from the pin:',
        'de': 'Die zuletzt gesehene Liste weicht vom Festgehaltenen ab:'},
    'MCP tool pins': {
        'en': 'MCP tool pins',
        'de': 'MCP-Werkzeug-Pins'},
    'Definitions': {
        'en': 'Definitions',
        'de': 'Definitionen'},
    'Choose a server to see its pinned tool definitions.': {
        'en': 'Choose a server to see its pinned tool definitions.',
        'de': 'Wählen Sie einen Server, um seine festgehaltenen Werkzeugdefinitionen zu sehen.'},
    'Show the pinned definitions and the list seen last (sandbox-ai mcp tools NAME)': {
        'en': 'Show the pinned definitions and the list seen last (sandbox-ai mcp tools NAME)',
        'de': 'Die festgehaltenen Definitionen und die zuletzt gesehene Liste zeigen (sandbox-ai mcp tools NAME)'},
    'Re-pin…': {
        'en': 'Re-pin…',
        'de': 'Neu festhalten…'},
    'Make the list the server gave last its pin (asked first)': {
        'en': 'Make the list the server gave last its pin (asked first)',
        'de': 'Die zuletzt gelieferte Liste des Servers festhalten (wird vorher gefragt)'},
    "Drop the pin: the server's next list is pinned anew (asked first)": {
        'en': "Drop the pin: the server's next list is pinned anew (asked first)",
        'de': 'Den Pin verwerfen: die nächste Liste des Servers wird neu festgehalten (wird vorher gefragt)'},
    'Reading the pinned MCP tool definitions…': {
        'en': 'Reading the pinned MCP tool definitions…',
        'de': 'Die festgehaltenen MCP-Werkzeugdefinitionen werden gelesen…'},
    'On the host': {
        'en': 'On the host',
        'de': 'Auf dem Host'},
    'Hidden-text findings:': {
        'en': 'Hidden-text findings:',
        'de': 'Funde der Prüfung auf verborgenen Text:'},
    'Cannot read the workspace reviews: {error}': {
        'en': 'Cannot read the workspace reviews: {error}',
        'de': 'Die Arbeitsordner-Prüfungen sind nicht lesbar: {error}'},
    '{count} change(s) in {runs} run(s), {open} open': {
        'en': '{count} change(s) in {runs} run(s), {open} open',
        'de': '{count} Änderungen in {runs} Läufen, {open} offen'},
    'No run changed a file the host runs or trusts.': {
        'en': 'No run changed a file the host runs or trusts.',
        'de': 'Kein Lauf hat eine Datei geändert, die der Host ausführt oder der er vertraut.'},
    'Restored already': {
        'en': 'Restored already',
        'de': 'Schon wiederhergestellt'},
    'Restoring {path}…': {
        'en': 'Restoring {path}…',
        'de': '{path} wird wiederhergestellt…'},
    'Keeping {path}…': {
        'en': 'Keeping {path}…',
        'de': '{path} wird behalten…'},
    '{path}: restored as it was at the start': {
        'en': '{path}: restored as it was at the start',
        'de': '{path}: wiederhergestellt wie beim Start'},
    '{path}: kept as the agent left it': {
        'en': '{path}: kept as the agent left it',
        'de': '{path}: behalten, wie der Agent sie hinterließ'},
    'Restore {path}': {
        'en': 'Restore {path}',
        'de': '{path} wiederherstellen'},
    'Cannot read the MCP tool pins: {error}': {
        'en': 'Cannot read the MCP tool pins: {error}',
        'de': 'Die MCP-Werkzeug-Pins sind nicht lesbar: {error}'},
    '{count} pinned server(s), {differ} whose last list differs': {
        'en': '{count} pinned server(s), {differ} whose last list differs',
        'de': '{count} festgehaltene Server, bei {differ} weicht die letzte Liste ab'},
    "No MCP tool definitions pinned yet (a server's first list is pinned after its run).": {
        'en': "No MCP tool definitions pinned yet (a server's first list is pinned after its run).",
        'de': 'Noch keine MCP-Werkzeugdefinitionen festgehalten (die erste Liste eines Servers wird nach seinem Lauf festgehalten).'},
    'Re-pin {server}': {
        'en': 'Re-pin {server}',
        'de': '{server} neu festhalten'},
    'Pin the list MCP server {server} gave last for {project}? Its later lists are compared with it: what changed in it is no longer asked about.': {
        'en': 'Pin the list MCP server {server} gave last for {project}? Its later lists are compared with it: what changed in it is no longer asked about.',
        'de': 'Die zuletzt gelieferte Liste des MCP-Servers {server} für {project} festhalten? Seine späteren Listen werden damit verglichen: was sich darin geändert hat, wird nicht mehr gefragt.'},
    'Re-pin': {
        'en': 'Re-pin',
        'de': 'Neu festhalten'},
    'Forget the pin of {server}': {
        'en': 'Forget the pin of {server}',
        'de': 'Den Pin von {server} vergessen'},
    'Drop the pin of MCP server {server} for {project}? Its next list is pinned without a question.': {
        'en': 'Drop the pin of MCP server {server} for {project}? Its next list is pinned without a question.',
        'de': 'Den Pin des MCP-Servers {server} für {project} verwerfen? Seine nächste Liste wird ohne Rückfrage festgehalten.'},
    '{server}: the list seen last is pinned now': {
        'en': '{server}: the list seen last is pinned now',
        'de': '{server}: die zuletzt gesehene Liste ist jetzt festgehalten'},
    '{server}: pin dropped': {
        'en': '{server}: pin dropped',
        'de': '{server}: Pin verworfen'},
    'Choose a change': {
        'en': 'Choose a change',
        'de': 'Wählen Sie eine Änderung'},
    "No before-state recorded: {why}. Keep it, or restore the start's checkpoint": {
        'en': "No before-state recorded: {why}. Keep it, or restore the start's checkpoint",
        'de': 'Kein Vorher-Zustand aufgezeichnet: {why}. Behalten Sie sie, oder stellen Sie den Sicherungspunkt des Starts wieder her'},
    'pinned': {
        'en': 'pinned',
        'de': 'festgehalten'},
    'Cannot read its definitions: {error}': {
        'en': 'Cannot read its definitions: {error}',
        'de': 'Seine Definitionen sind nicht lesbar: {error}'},
    'Choose a server': {
        'en': 'Choose a server',
        'de': 'Wählen Sie einen Server'},
    'No list was seen since it was pinned': {
        'en': 'No list was seen since it was pinned',
        'de': 'Seit dem Festhalten wurde keine Liste gesehen'},
    '(not named: pinned before 0.1.133)': {
        'en': '(not named: pinned before 0.1.133)',
        'de': '(nicht genannt: vor 0.1.133 festgehalten)'},
    'seen last': {
        'en': 'seen last',
        'de': 'zuletzt gesehen'},
    'The list seen last is the pinned one': {
        'en': 'The list seen last is the pinned one',
        'de': 'Die zuletzt gesehene Liste ist die festgehaltene'},
    'no before-state recorded': {
        'en': 'no before-state recorded',
        'de': 'kein Vorher-Zustand aufgezeichnet'},
    '(not named)': {
        'en': '(not named)',
        'de': '(nicht genannt)'},
    'Workspace review ({count})': {
        'en': 'Workspace review ({count})',
        'de': 'Arbeitsordner-Prüfung ({count})'},
    'Go to Terminals': {
        'en': 'Go to Terminals',
        'de': 'Zu Terminals'},
    'Go to Sessions': {
        'en': 'Go to Sessions',
        'de': 'Zu Sitzungen'},
    'Choose a run (not a project).': {
        'en': 'Choose a run (not a project).',
        'de': 'Wählen Sie einen Lauf (kein Projekt).'},
    "An MCP server's sandbox: it has no terminal of its own (on Sessions it is below the start it serves).": {
        'en': "An MCP server's sandbox: it has no terminal of its own (on Sessions it is below the start it serves).",
        'de': 'Die Sandbox eines MCP-Servers: sie hat kein eigenes Terminal (in Sitzungen steht sie unter dem Start, dem sie dient).'},
    '{name} is not listed in Sessions: it has ended, or it is not read yet.': {
        'en': '{name} is not listed in Sessions: it has ended, or it is not read yet.',
        'de': '{name} steht nicht in Sitzungen: Sie ist beendet oder wurde noch nicht gelesen.'},
    '{name} has no terminal to attach to: {why}': {
        'en': '{name} has no terminal to attach to: {why}',
        'de': '{name} hat kein Terminal zum Verbinden: {why}'},
    'Its terminal is not there yet (it is starting): try again in a moment.': {
        'en': 'Its terminal is not there yet (it is starting): try again in a moment.',
        'de': 'Sein Terminal ist noch nicht da (es startet noch): versuchen Sie es gleich noch einmal.'},
    'The sandbox may no longer reach or use:': {
        'en': 'The sandbox may no longer reach or use:',
        'de': 'Die Sandbox darf nicht mehr erreichen oder nutzen:'},
    'API key (given during the run)': {
        'en': 'API key (given during the run)',
        'de': 'API-Schlüssel (im Lauf übergeben)'},
    'Git login (token in the sandbox)': {
        'en': 'Git login (token in the sandbox)',
        'de': 'Git-Login (Token in der Sandbox)'},
    'Git login (given during the run)': {
        'en': 'Git login (given during the run)',
        'de': 'Git-Login (im Lauf übergeben)'},
    'Given to sandboxes': {
        'en': 'Given to sandboxes',
        'de': 'An Sandboxen übergeben'},
    '{run} has the Git login for {url} (user {user}) now: its connection proxy logs in with it until the run ends; the token is not in the sandbox. To check: sandbox-ai net show {id}': {
        'en': '{run} has the Git login for {url} (user {user}) now: its connection proxy logs in with it until the run ends; the token is not in the sandbox. To check: sandbox-ai net show {id}',
        'de': '{run} hat jetzt den Git-Login für {url} (Benutzer {user}): Sein Verbindungs-Proxy meldet sich damit an, bis der Lauf endet; das Token ist nicht in der Sandbox. Zum Prüfen: sandbox-ai net show {id}'},
    'Change the login for {name}?': {
        'en': 'Change the login for {name}?',
        'de': 'Den Login für {name} ändern?'},
    'It is for the starts from now on: a sandbox that runs keeps the login it was started with.': {
        'en': 'It is for the starts from now on: a sandbox that runs keeps the login it was started with.',
        'de': 'Das gilt für die Starts ab jetzt: Eine laufende Sandbox behält den Login, mit dem sie gestartet wurde.'},
    'Edit Git login': {
        'en': 'Edit Git login',
        'de': 'Git-Login bearbeiten'},
    'The login for {url} is changed for the starts from now on. {count} sandbox(es) run with what they were started with: {names}.\n\nGive the login as it is now to one of them?': {
        'en': 'The login for {url} is changed for the starts from now on. {count} sandbox(es) run with what they were started with: {names}.\n\nGive the login as it is now to one of them?',
        'de': 'Der Login für {url} ist für die Starts ab jetzt geändert. {count} Sandboxen laufen mit dem, womit sie gestartet wurden: {names}.\n\nDen Login, wie er jetzt ist, an eine von ihnen übergeben?'},
    'Edit publish login': {
        'en': 'Edit publish login',
        'de': 'Veröffentlichungs-Login bearbeiten'},
    'Replace value…': {
        'en': 'Replace value…',
        'de': 'Wert ersetzen…'},
    'Type a new token: it replaces the value of the secret named below (the one kept is never shown)': {
        'en': 'Type a new token: it replaces the value of the secret named below (the one kept is never shown)',
        'de': 'Geben Sie ein neues Token ein: Es ersetzt den Wert des unten genannten Geheimnisses (das gespeicherte wird nie gezeigt)'},
    'Keep its secret (or choose another)': {
        'en': 'Keep its secret (or choose another)',
        'de': 'Sein Geheimnis behalten (oder ein anderes wählen)'},
    'Give to a sandbox on another host…': {
        'en': 'Give to a sandbox on another host…',
        'de': 'An Sandbox auf anderem Host übergeben…'},
    'Give the secret {secret} to {run} as a Git login for https://{host} (user {user}), until it ends? Its connection proxy logs in with it on the wire from now on (git push); the token does not enter the sandbox.': {
        'en': 'Give the secret {secret} to {run} as a Git login for https://{host} (user {user}), until it ends? Its connection proxy logs in with it on the wire from now on (git push); the token does not enter the sandbox.',
        'de': 'Das Geheimnis {secret} als Git-Login für https://{host} (Benutzer {user}) an {run} übergeben, bis er endet? Sein Verbindungs-Proxy meldet sich ab jetzt auf der Leitung damit an (git push); das Token kommt nicht in die Sandbox.'},
    "For a sandbox on another host of sandbox-ai hosts: the secret is sent there first (asked first; its value goes over SSH on standard input into that host's secret store, never in a command line or a file - sandbox-ai secrets send NAME HOST), then given there": {
        'en': "For a sandbox on another host of sandbox-ai hosts: the secret is sent there first (asked first; its value goes over SSH on standard input into that host's secret store, never in a command line or a file - sandbox-ai secrets send NAME HOST), then given there",
        'de': 'Für eine Sandbox auf einem anderen Host von sandbox-ai hosts: Das Geheimnis wird zuerst dorthin gesendet (mit Rückfrage; sein Wert geht über SSH auf der Standardeingabe in den Geheimnisspeicher jenes Hosts, nie in einer Befehlszeile oder Datei - sandbox-ai secrets send NAME HOST), dann dort übergeben'},
    "This is for this machine's credentials (choose This machine above). What is kept on {host} is given to a sandbox there with Give to a running sandbox….": {
        'en': "This is for this machine's credentials (choose This machine above). What is kept on {host} is given to a sandbox there with Give to a running sandbox….",
        'de': 'Das ist für die Zugangsdaten dieses Rechners (wählen Sie oben Dieser Rechner). Was auf {host} gespeichert ist, übergeben Sie einer Sandbox dort mit An laufende Sandbox übergeben….'},
    'Sending the secret to {host}…': {
        'en': 'Sending the secret to {host}…',
        'de': 'Das Geheimnis wird an {host} gesendet…'},
    'The secret {name} is kept on {host} now.': {
        'en': 'The secret {name} is kept on {host} now.',
        'de': 'Das Geheimnis {name} ist jetzt auf {host} gespeichert.'},
    '{run} has the Git login for {url} (user {user}) now, in the sandbox: its git logs in with it until the run ends, and the agent can read the token. To check: sandbox-ai net show {id}': {
        'en': '{run} has the Git login for {url} (user {user}) now, in the sandbox: its git logs in with it until the run ends, and the agent can read the token. To check: sandbox-ai net show {id}',
        'de': '{run} hat jetzt den Git-Login für {url} (Benutzer {user}), in der Sandbox: Ihr Git meldet sich damit an, bis der Lauf endet, und der Agent kann das Token lesen. Zum Prüfen: sandbox-ai net show {id}'},
    'Give to a sandbox on another host': {
        'en': 'Give to a sandbox on another host',
        'de': 'An eine Sandbox auf einem anderen Host übergeben'},
    'Type a new value: it replaces the one kept, which is never shown': {
        'en': 'Type a new value: it replaces the one kept, which is never shown',
        'de': 'Geben Sie einen neuen Wert ein: Er ersetzt den gespeicherten, der nie gezeigt wird'},
    'the new value (passed on standard input; a kept one is never read back)': {
        'en': 'the new value (passed on standard input; a kept one is never read back)',
        'de': 'der neue Wert (über die Standardeingabe übergeben; ein gespeicherter wird nie zurückgelesen)'},
    'New value': {
        'en': 'New value',
        'de': 'Neuer Wert'},
    'Start its agent again inside the sandbox (its conversation continues)': {
        'en': 'Start its agent again inside the sandbox (its conversation continues)',
        'de': 'Ihren Agenten in der Sandbox neu starten (sein Gespräch geht weiter)'},
    '(as the file says)': {
        'en': '(as the file says)',
        'de': '(laut Datei)'},
    'the stored login': {
        'en': 'the stored login',
        'de': 'die gespeicherte Anmeldung'},
    'the login of session {name}': {
        'en': 'the login of session {name}',
        'de': 'die Anmeldung der Sitzung {name}'},
    'Reading the login…': {
        'en': 'Reading the login…',
        'de': 'Die Anmeldung wird gelesen…'},
    'Give {source} ({agent}) to {run}? Its agent works as that account from now on.': {
        'en': 'Give {source} ({agent}) to {run}? Its agent works as that account from now on.',
        'de': '{source} ({agent}) an {run} übergeben? Ihr Agent arbeitet ab jetzt als dieses Konto.'},
    'The two then share the login: subscription logins rotate their refresh tokens, and two sandboxes that refresh the same one can log each other out.': {
        'en': 'The two then share the login: subscription logins rotate their refresh tokens, and two sandboxes that refresh the same one can log each other out.',
        'de': 'Die beiden teilen sich dann die Anmeldung: Abo-Anmeldungen rotieren ihre Refresh-Tokens, und zwei Sandboxen, die dieselbe erneuern, können sich gegenseitig abmelden.'},
    '{run} has the {agent} login now.': {
        'en': '{run} has the {agent} login now.',
        'de': '{run} hat jetzt die {agent}-Anmeldung.'},
    '{run}: nothing was given.': {
        'en': '{run}: nothing was given.',
        'de': '{run}: Es wurde nichts übergeben.'},
    'Given to running sandboxes': {
        'en': 'Given to running sandboxes',
        'de': 'An laufende Sandboxen übergeben'},
    'What each sandbox that runs was given while it runs (Give to a running sandbox…, sandbox-ai git-logins give, secrets give): until it ends, or until you take it back here.': {
        'en': 'What each sandbox that runs was given while it runs (Give to a running sandbox…, sandbox-ai git-logins give, secrets give): until it ends, or until you take it back here.',
        'de': 'Was jede laufende Sandbox im Lauf bekommen hat (An laufende Sandbox übergeben…, sandbox-ai git-logins give, secrets give): bis sie endet, oder bis Sie es hier zurücknehmen.'},
    'Change the selected login: its server, its user, which secret holds the token (sandbox-ai {command} edit); Replace value… takes a new token - the one kept is never shown': {
        'en': 'Change the selected login: its server, its user, which secret holds the token (sandbox-ai {command} edit); Replace value… takes a new token - the one kept is never shown',
        'de': 'Den gewählten Login ändern: seinen Server, seinen Benutzer, welches Geheimnis das Token hält (sandbox-ai {command} edit); Wert ersetzen… nimmt ein neues Token - das gespeicherte wird nie gezeigt'},
    'The token typed replaces the value of the secret {secret}, for everything that names it.': {
        'en': 'The token typed replaces the value of the secret {secret}, for everything that names it.',
        'de': 'Das eingegebene Token ersetzt den Wert des Geheimnisses {secret}, für alles, was es nennt.'},
    'Not changed: the login for {name} stays as it is.': {
        'en': 'Not changed: the login for {name} stays as it is.',
        'de': 'Nicht geändert: Der Login für {name} bleibt, wie er ist.'},
    'Give…': {
        'en': 'Give…',
        'de': 'Übergeben…'},
    'The stored login of the selected agent for a sandbox that runs already (sandbox-ai login give RUN): put into its HOME as a start does; Claude Code reads it again by itself, the other agents are started again inside the sandbox (asked)': {
        'en': 'The stored login of the selected agent for a sandbox that runs already (sandbox-ai login give RUN): put into its HOME as a start does; Claude Code reads it again by itself, the other agents are started again inside the sandbox (asked)',
        'de': 'Die gespeicherte Anmeldung des gewählten Agenten für eine Sandbox, die schon läuft (sandbox-ai login give LAUF): in ihr HOME gelegt, wie ein Start es tut; Claude Code liest sie von selbst neu, die anderen Agenten werden in der Sandbox neu gestartet (mit Rückfrage)'},
    'The selected secret: another name (sandbox-ai secrets rename, carried through every login, VPN profile, project file and kept start that names it) or Replace value… (a new value typed; the one kept is never shown)': {
        'en': 'The selected secret: another name (sandbox-ai secrets rename, carried through every login, VPN profile, project file and kept start that names it) or Replace value… (a new value typed; the one kept is never shown)',
        'de': 'Das gewählte Geheimnis: ein anderer Name (sandbox-ai secrets rename, nachgezogen in jedem Login, VPN-Profil, jeder Projektdatei und jedem aufbewahrten Start, die es nennen) oder Wert ersetzen… (ein neuer Wert wird eingegeben; der gespeicherte wird nie gezeigt)'},
    'Not renamed: the secret {name} keeps its name.': {
        'en': 'Not renamed: the secret {name} keeps its name.',
        'de': 'Nicht umbenannt: Das Geheimnis {name} behält seinen Namen.'},
    'Send the secret': {
        'en': 'Send the secret',
        'de': 'Geheimnis senden'},
    "Send the secret {secret} of this machine to {host}?\n\nIts value goes over the SSH connection to {host}, on standard input, into that host's secret store (sandbox-ai secrets) and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way. To take it away there later: the Secrets tab with {host} chosen, Remove….": {
        'en': "Send the secret {secret} of this machine to {host}?\n\nIts value goes over the SSH connection to {host}, on standard input, into that host's secret store (sandbox-ai secrets) and is kept there from then on: whoever controls {host} can use it. It is never in a command line, a log or a file on the way. To take it away there later: the Secrets tab with {host} chosen, Remove….",
        'de': 'Das Geheimnis {secret} dieses Rechners an {host} senden?\n\nSein Wert geht über die SSH-Verbindung zu {host}, auf der Standardeingabe, in den Geheimnisspeicher jenes Hosts (sandbox-ai secrets) und bleibt dort gespeichert: Wer {host} kontrolliert, kann es nutzen. Unterwegs steht er nie in einer Befehlszeile, einem Protokoll oder einer Datei. Um es dort später zu entfernen: der Tab Geheimnisse mit {host} gewählt, Entfernen….'},
    'Send': {
        'en': 'Send',
        'de': 'Senden'},
    'Not sent to {host}: {error}': {
        'en': 'Not sent to {host}: {error}',
        'de': 'Nicht an {host} gesendet: {error}'},
    'Give into the sandbox': {
        'en': 'Give into the sandbox',
        'de': 'In die Sandbox übergeben'},
    'The host whose sandbox gets the secret {secret}:': {
        'en': 'The host whose sandbox gets the secret {secret}:',
        'de': 'Der Host, dessen Sandbox das Geheimnis {secret} bekommt:'},
    'The secret is kept on that host first (asked next), then given to a sandbox that runs there.': {
        'en': 'The secret is kept on that host first (asked next), then given to a sandbox that runs there.',
        'de': 'Das Geheimnis wird zuerst auf jenem Host gespeichert (Rückfrage folgt), dann an eine Sandbox übergeben, die dort läuft.'},
    'Edit secret': {
        'en': 'Edit secret',
        'de': 'Geheimnis bearbeiten'},
    'Used by: {uses}': {
        'en': 'Used by: {uses}',
        'de': 'Genutzt von: {uses}'},
    'Enter the new value, or untick Replace value….': {
        'en': 'Enter the new value, or untick Replace value….',
        'de': 'Geben Sie den neuen Wert ein, oder nehmen Sie den Haken bei Wert ersetzen… weg.'},
    'The value must be one line of 1-8192 characters.': {
        'en': 'The value must be one line of 1-8192 characters.',
        'de': 'Der Wert muss eine Zeile mit 1-8192 Zeichen sein.'},
    'The sandbox that gets the {agent} login ({source}):': {
        'en': 'The sandbox that gets the {agent} login ({source}):',
        'de': 'Die Sandbox, die die {agent}-Anmeldung bekommt ({source}):'},
    'This agent reads its login when it starts: without a restart it goes on with the login it has (sandbox-ai kits restart-agent NAME later does the same). Claude Code reads its login file again by itself.': {
        'en': 'This agent reads its login when it starts: without a restart it goes on with the login it has (sandbox-ai kits restart-agent NAME later does the same). Claude Code reads its login file again by itself.',
        'de': 'Dieser Agent liest seine Anmeldung beim Start: Ohne Neustart arbeitet er mit der Anmeldung weiter, die er hat (sandbox-ai kits restart-agent NAME tut später dasselbe). Claude Code liest seine Anmeldedatei von selbst neu.'},
    'fingerprint': {
        'en': 'fingerprint',
        'de': 'Fingerabdruck'},
    'Its agent was started again.': {
        'en': 'Its agent was started again.',
        'de': 'Ihr Agent wurde neu gestartet.'},
    'Take the selected login or key back from its sandbox, at once (sandbox-ai git-logins revoke, secrets revoke); a host a key opened stays allowed': {
        'en': 'Take the selected login or key back from its sandbox, at once (sandbox-ai git-logins revoke, secrets revoke); a host a key opened stays allowed',
        'de': 'Den gewählten Login oder Schlüssel sofort von seiner Sandbox zurücknehmen (sandbox-ai git-logins revoke, secrets revoke); ein Host, den ein Schlüssel geöffnet hat, bleibt erlaubt'},
    'Choose what to take back first.': {
        'en': 'Choose what to take back first.',
        'de': 'Wählen Sie zuerst, was zurückgenommen werden soll.'},
    'Taken back from {count} of {total} sandboxes.': {
        'en': 'Taken back from {count} of {total} sandboxes.',
        'de': 'Von {count} von {total} Sandboxen zurückgenommen.'},
    'No other host is known: add one on the Hosts page (sandbox-ai hosts add NAME USER@HOST).': {
        'en': 'No other host is known: add one on the Hosts page (sandbox-ai hosts add NAME USER@HOST).',
        'de': 'Kein anderer Host ist bekannt: Fügen Sie einen auf der Seite Hosts hinzu (sandbox-ai hosts add NAME USER@HOST).'},
    'Not sent: the secret {name} on {host} stays as it is.': {
        'en': 'Not sent: the secret {name} on {host} stays as it is.',
        'de': 'Nicht gesendet: Das Geheimnis {name} auf {host} bleibt, wie es ist.'},
    "{run} cannot be given the Git login for {url} through its connection proxy.\n\nThe only other way puts the token into the sandbox's session folder for its Git: the agent can read it there. Give it so?\n\n{why}": {
        'en': "{run} cannot be given the Git login for {url} through its connection proxy.\n\nThe only other way puts the token into the sandbox's session folder for its Git: the agent can read it there. Give it so?\n\n{why}",
        'de': '{run} kann den Git-Login für {url} nicht über seinen Verbindungs-Proxy bekommen.\n\nDer einzige andere Weg legt das Token in das Sitzungsordner der Sandbox für ihr Git: Der Agent kann es dort lesen. So übergeben?\n\n{why}'},
    'account': {
        'en': 'account',
        'de': 'Konto'},
    'organization': {
        'en': 'organization',
        'de': 'Organisation'},
    'plan': {
        'en': 'plan',
        'de': 'Tarif'},
    'kind': {
        'en': 'kind',
        'de': 'Art'},
    '{run} has this login already: nothing to give.': {
        'en': '{run} has this login already: nothing to give.',
        'de': '{run} hat diese Anmeldung schon: nichts zu übergeben.'},
    'It replaces the login the sandbox has now, of the same account.': {
        'en': 'It replaces the login the sandbox has now, of the same account.',
        'de': 'Sie ersetzt die Anmeldung, die die Sandbox jetzt hat, vom selben Konto.'},
    'It replaces the login the sandbox has now, of ANOTHER account (or one that cannot be told).': {
        'en': 'It replaces the login the sandbox has now, of ANOTHER account (or one that cannot be told).',
        'de': 'Sie ersetzt die Anmeldung, die die Sandbox jetzt hat, von einem ANDEREN Konto (oder einem, das sich nicht bestimmen lässt).'},
    'Its agent is started again inside the sandbox: what it does right now ends, its conversation continues.': {
        'en': 'Its agent is started again inside the sandbox: what it does right now ends, its conversation continues.',
        'de': 'Ihr Agent wird in der Sandbox neu gestartet: Was er gerade tut, endet, sein Gespräch geht weiter.'},
    '{agent} reads its login when it starts: until its agent is started again (sandbox-ai kits restart-agent), it goes on with the login it has.': {
        'en': '{agent} reads its login when it starts: until its agent is started again (sandbox-ai kits restart-agent), it goes on with the login it has.',
        'de': '{agent} liest seine Anmeldung beim Start: Bis der Agent neu gestartet wird (sandbox-ai kits restart-agent), arbeitet er mit der Anmeldung weiter, die er hat.'},
    'with its proxy': {
        'en': 'with its proxy',
        'de': 'bei ihrem Proxy'},
    'Git login for {url}': {
        'en': 'Git login for {url}',
        'de': 'Git-Login für {url}'},
    'API key {name} for {host}': {
        'en': 'API key {name} for {host}',
        'de': 'API-Schlüssel {name} für {host}'},
    'Rename the secret {old} to {new}?\n\nIts name is changed in everything sandbox-ai keeps that names it: Git and publish logins, identities, VPN profiles, the options of trusted project files and of kept starts. What still names {old} afterwards is said (an LLM server, an MCP server, a project file changed since you trusted it). A sandbox that runs has the value already: nothing changes for it.': {
        'en': 'Rename the secret {old} to {new}?\n\nIts name is changed in everything sandbox-ai keeps that names it: Git and publish logins, identities, VPN profiles, the options of trusted project files and of kept starts. What still names {old} afterwards is said (an LLM server, an MCP server, a project file changed since you trusted it). A sandbox that runs has the value already: nothing changes for it.',
        'de': 'Das Geheimnis {old} in {new} umbenennen?\n\nSein Name wird in allem geändert, was sandbox-ai speichert und es nennt: Git- und Veröffentlichungs-Logins, Identitäten, VPN-Profile, die Optionen vertrauter Projektdateien und aufbewahrter Starts. Was danach noch {old} nennt, wird gesagt (ein LLM-Server, ein MCP-Server, eine Projektdatei, die sich seit Ihrem Vertrauen geändert hat). Eine laufende Sandbox hat den Wert schon: Für sie ändert sich nichts.'},
    'Not given to {run}: its proxy cannot log in there, and the token was not put into the sandbox.': {
        'en': 'Not given to {run}: its proxy cannot log in there, and the token was not put into the sandbox.',
        'de': 'Nicht an {run} übergeben: Sein Proxy kann sich dort nicht anmelden, und das Token wurde nicht in die Sandbox gelegt.'},
    'No other sandbox of {agent} runs now: a login is given to a sandbox that runs (a stopped one takes the stored login at its next start).': {
        'en': 'No other sandbox of {agent} runs now: a login is given to a sandbox that runs (a stopped one takes the stored login at its next start).',
        'de': 'Keine andere Sandbox von {agent} läuft jetzt: Eine Anmeldung wird einer laufenden Sandbox übergeben (eine gestoppte nimmt die gespeicherte Anmeldung bei ihrem nächsten Start).'},
    'in the sandbox (the agent can read it)': {
        'en': 'in the sandbox (the agent can read it)',
        'de': 'in der Sandbox (der Agent kann es lesen)'},
    'As': {
        'en': 'As',
        'de': 'Als'},
    'Take these back from their sandboxes, at once? What a sandbox does with one right now fails; a host a key opened stays allowed.': {
        'en': 'Take these back from their sandboxes, at once? What a sandbox does with one right now fails; a host a key opened stays allowed.',
        'de': 'Diese sofort von ihren Sandboxen zurücknehmen? Was eine Sandbox gerade damit tut, schlägt fehl; ein Host, den ein Schlüssel geöffnet hat, bleibt erlaubt.'},
    'The new value is for the starts from now on: a sandbox that runs keeps the one it was given (Give to a running sandbox… gives it the new one).': {
        'en': 'The new value is for the starts from now on: a sandbox that runs keeps the one it was given (Give to a running sandbox… gives it the new one).',
        'de': 'Der neue Wert gilt für die Starts ab jetzt: Eine laufende Sandbox behält den, den sie bekommen hat (An laufende Sandbox übergeben… gibt ihr den neuen).'},
    "Copy this session's login into another sandbox of its agent that runs on this host (sandbox-ai login give RUN --from-session NAME); shown first, asked first": {
        'en': "Copy this session's login into another sandbox of its agent that runs on this host (sandbox-ai login give RUN --from-session NAME); shown first, asked first",
        'de': 'Die Anmeldung dieser Sitzung in eine andere Sandbox ihres Agenten kopieren, die auf diesem Host läuft (sandbox-ai login give LAUF --from-session NAME); erst gezeigt, mit Rückfrage'},
    'The secrets and Git logins of {host}, where the selected start runs: the Credentials page with that host chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it was given during its run, each taken back with Revoke…': {
        'en': 'The secrets and Git logins of {host}, where the selected start runs: the Credentials page with that host chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it was given during its run, each taken back with Revoke…',
        'de': 'Die Geheimnisse und Git-Logins von {host}, wo der gewählte Start läuft: die Seite Zugangsdaten mit diesem Host gewählt (An laufende Sandbox übergeben… gibt diesem Start einen). Für einen laufenden Start: was er im Lauf bekommen hat, jedes mit Zurücknehmen… zurückzunehmen'},
    'The secrets and Git logins of this machine, where the selected start runs: the Credentials page with this machine chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it was given during its run, each taken back with Revoke…': {
        'en': 'The secrets and Git logins of this machine, where the selected start runs: the Credentials page with this machine chosen (Give to a running sandbox… gives one to this start). For a start that runs: what it was given during its run, each taken back with Revoke…',
        'de': 'Die Geheimnisse und Git-Logins dieses Rechners, wo der gewählte Start läuft: die Seite Zugangsdaten mit diesem Rechner gewählt (An laufende Sandbox übergeben… gibt diesem Start einen). Für einen laufenden Start: was er im Lauf bekommen hat, jedes mit Zurücknehmen… zurückzunehmen'},
    'Secret with USER:PASSWORD (OpenVPN)': {
        'en': 'Secret with USER:PASSWORD (OpenVPN)',
        'de': 'Geheimnis mit BENUTZER:PASSWORT (OpenVPN)'},
    'Secret with the account number (Mullvad)': {
        'en': 'Secret with the account number (Mullvad)',
        'de': 'Geheimnis mit der Kontonummer (Mullvad)'},
    'Secret with the auth key (Tailscale)': {
        'en': 'Secret with the auth key (Tailscale)',
        'de': 'Geheimnis mit dem Auth-Key (Tailscale)'},
    'Exit node (Tailscale)': {
        'en': 'Exit node (Tailscale)',
        'de': 'Exit-Node (Tailscale)'},
    'Login server (Headscale)': {
        'en': 'Login server (Headscale)',
        'de': 'Login-Server (Headscale)'},
    'Node name (Tailscale)': {
        'en': 'Node name (Tailscale)',
        'de': 'Name des Knotens (Tailscale)'},
    'Exit countries (Tor: de, or de,nl)': {
        'en': 'Exit countries (Tor: de, or de,nl)',
        'de': 'Exit-Länder (Tor: de, oder de,nl)'},
    'Bootstrap timeout, seconds (Tor)': {
        'en': 'Bootstrap timeout, seconds (Tor)',
        'de': 'Bootstrap-Zeitlimit, Sekunden (Tor)'},
    'Bootstrap attempts (Tor)': {
        'en': 'Bootstrap attempts (Tor)',
        'de': 'Bootstrap-Versuche (Tor)'},
    'Bootstrap stall, seconds (Tor)': {
        'en': 'Bootstrap stall, seconds (Tor)',
        'de': 'Bootstrap-Stillstand, Sekunden (Tor)'},
    'Change the profile in place (sandbox-ai vpn set): its provider, which secret holds its login or auth key, its exit node ... - its keys stay, and are never shown; a new key file is Add… with the same name': {
        'en': 'Change the profile in place (sandbox-ai vpn set): its provider, which secret holds its login or auth key, its exit node ... - its keys stay, and are never shown; a new key file is Add… with the same name',
        'de': 'Das Profil an Ort und Stelle ändern (sandbox-ai vpn set): seinen Anbieter, welches Geheimnis seine Anmeldung oder seinen Auth-Key hält, seinen Exit-Node ... - seine Schlüssel bleiben und werden nie gezeigt; eine neue Schlüsseldatei ist Hinzufügen… mit demselben Namen'},
    'Edit VPN profile {name} ({kind}) on {host}': {
        'en': 'Edit VPN profile {name} ({kind}) on {host}',
        'de': 'VPN-Profil {name} ({kind}) auf {host} bearbeiten'},
    'Choose a profile in the list first.': {
        'en': 'Choose a profile in the list first.',
        'de': 'Wählen Sie zuerst ein Profil in der Liste.'},
    'Change the VPN profile {name}? It is for the starts from now on: a sandbox that runs keeps the VPN it was started with.': {
        'en': 'Change the VPN profile {name}? It is for the starts from now on: a sandbox that runs keeps the VPN it was started with.',
        'de': 'Das VPN-Profil {name} ändern? Das gilt für die Starts ab jetzt: Eine laufende Sandbox behält das VPN, mit dem sie gestartet wurde.'},
    'Edit VPN profile': {
        'en': 'Edit VPN profile',
        'de': 'VPN-Profil bearbeiten'},
    "The profile's keys stay as they are and are not shown. A new key or configuration file: Add… with the same name.": {
        'en': "The profile's keys stay as they are and are not shown. A new key or configuration file: Add… with the same name.",
        'de': 'Die Schlüssel des Profils bleiben, wie sie sind, und werden nicht gezeigt. Eine neue Schlüssel- oder Konfigurationsdatei: Hinzufügen… mit demselben Namen.'},
    'The sandbox-ai on {host} is older and cannot change a profile in place: update it, or add the profile again (Add…).': {
        'en': 'The sandbox-ai on {host} is older and cannot change a profile in place: update it, or add the profile again (Add…).',
        'de': 'Das sandbox-ai auf {host} ist älter und kann ein Profil nicht an Ort und Stelle ändern: Aktualisieren Sie es, oder fügen Sie das Profil erneut hinzu (Hinzufügen…).'},
    # == Sessions page: its own tabs, icon rows (2026-11-19) ==
    'Show button texts beside the icons': {
        'en': 'Show button texts beside the icons',
        'de': 'Beschriftungen der Schaltflächen neben den Symbolen zeigen'},
    'What a session can do: attach, pause, resume, delete, move, export': {
        'en': 'What a session can do: attach, pause, resume, delete, move, export',
        'de': 'Was eine Sitzung kann: verbinden, pausieren, fortsetzen, löschen, verschieben, exportieren'},
    'What a running start may reach and use, changed until it ends': {
        'en': 'What a running start may reach and use, changed until it ends',
        'de': 'Was ein laufender Start erreichen und nutzen darf, geändert bis er endet'},
    'nothing starts by itself: Start starts it (a Start pressed meanwhile goes on now, in a tab of its own)': {
        'en': 'nothing starts by itself: Start starts it (a Start pressed meanwhile goes on now, in a tab of its own)',
        'de': 'nichts startet von selbst: Start startet es (wurde inzwischen Start gedrückt, geht es jetzt weiter, in einem eigenen Tab)'},
    'the board is checked again; Start starts it': {
        'en': 'the board is checked again; Start starts it',
        'de': 'das Board wird erneut geprüft; Start startet es'},
    'Open the MCP servers page': {
        'en': 'Open the MCP servers page',
        'de': 'Seite MCP-Server öffnen'},
    'MCP server {name}: no catalog of {host} has it (sandbox-ai mcp catalog there), so it is not added and the start does not go on - define it on the MCP servers page, or take it off the start.': {
        'en': 'MCP server {name}: no catalog of {host} has it (sandbox-ai mcp catalog there), so it is not added and the start does not go on - define it on the MCP servers page, or take it off the start.',
        'de': 'MCP-Server {name}: kein Katalog von {host} hat ihn (sandbox-ai mcp catalog dort), daher wird er nicht hinzugefügt und der Start geht nicht weiter - legen Sie ihn auf der Seite MCP-Server an oder nehmen Sie ihn aus dem Start.'},
    'MCP server {name}: not added - it is in several catalogs and none was chosen (the MCP servers page adds the one you want).': {
        'en': 'MCP server {name}: not added - it is in several catalogs and none was chosen (the MCP servers page adds the one you want).',
        'de': 'MCP-Server {name}: nicht hinzugefügt - er steht in mehreren Katalogen und keiner wurde gewählt (die Seite MCP-Server fügt den gewünschten hinzu).'},
    '{name} is in several catalogs of {host}: {list}. Which one is added?': {
        'en': '{name} is in several catalogs of {host}: {list}. Which one is added?',
        'de': '{name} steht in mehreren Katalogen von {host}: {list}. Welcher wird hinzugefügt?'},
    '{target} needs a folder of this machine.': {
        'en': '{target} needs a folder of this machine.',
        'de': '{target} braucht einen Ordner dieses Rechners.'},
    '{target} needs a folder of {host} (… chooses one there).': {
        'en': '{target} needs a folder of {host} (… chooses one there).',
        'de': '{target} braucht einen Ordner von {host} (… wählt einen dort).'},
    'A folder of {host} is an absolute path (/… or ~/…).': {
        'en': 'A folder of {host} is an absolute path (/… or ~/…).',
        'de': 'Ein Ordner von {host} ist ein absoluter Pfad (/… oder ~/…).'},
    'Looking at the folders on {host}…': {
        'en': 'Looking at the folders on {host}…',
        'de': 'Die Ordner auf {host} werden angesehen…'},
    'is not a folder': {
        'en': 'is not a folder',
        'de': 'ist kein Ordner'},
    'is a symbolic link (not followed)': {
        'en': 'is a symbolic link (not followed)',
        'de': 'ist ein symbolischer Link (ihm wird nicht gefolgt)'},
    'is no absolute path': {
        'en': 'is no absolute path',
        'de': 'ist kein absoluter Pfad'},
    'These folders of {host} cannot be given to {name}:': {
        'en': 'These folders of {host} cannot be given to {name}:',
        'de': 'Diese Ordner von {host} können {name} nicht gegeben werden:'},
    'Choose folders of {host} (… lists them there), then add it again.': {
        'en': 'Choose folders of {host} (… lists them there), then add it again.',
        'de': 'Wählen Sie Ordner von {host} (… listet sie dort) und fügen Sie ihn dann erneut hinzu.'},
    'Not there on {host}: {list}\n\nCreate these folders there (empty, only you can open them) and add {name} with them, read-only?': {
        'en': 'Not there on {host}: {list}\n\nCreate these folders there (empty, only you can open them) and add {name} with them, read-only?',
        'de': 'Auf {host} nicht vorhanden: {list}\n\nDiese Ordner dort anlegen (leer, nur Sie können sie öffnen) und {name} mit ihnen hinzufügen, nur lesbar?'},
    'Create and add': {
        'en': 'Create and add',
        'de': 'Anlegen und hinzufügen'},
    '{name} was not added: its folders are not there on {host}.': {
        'en': '{name} was not added: its folders are not there on {host}.',
        'de': '{name} wurde nicht hinzugefügt: seine Ordner sind auf {host} nicht vorhanden.'},
    'The folders could not be created on {host}: {error}': {
        'en': 'The folders could not be created on {host}: {error}',
        'de': 'Die Ordner konnten auf {host} nicht angelegt werden: {error}'},
    '{host} did not say what it has of {list} ({error}): the launcher checks it at the start.': {
        'en': '{host} did not say what it has of {list} ({error}): the launcher checks it at the start.',
        'de': '{host} hat nicht gesagt, was er von {list} hat ({error}): der Launcher prüft es beim Start.'},
    'Not started: {host} did not say which MCP servers it has ({error}), so {names} could not be added there. Start again to read it once more, or add them on the MCP servers page.': {
        'en': 'Not started: {host} did not say which MCP servers it has ({error}), so {names} could not be added there. Start again to read it once more, or add them on the MCP servers page.',
        'de': 'Nicht gestartet: {host} hat nicht gesagt, welche MCP-Server er hat ({error}), daher konnten {names} dort nicht hinzugefügt werden. Starten Sie erneut, um es noch einmal zu lesen, oder fügen Sie sie auf der Seite MCP-Server hinzu.'},
    'Not started: the launcher on {host} does not know the MCP servers {names}, although they were looked for there: {refusal}': {
        'en': 'Not started: the launcher on {host} does not know the MCP servers {names}, although they were looked for there: {refusal}',
        'de': 'Nicht gestartet: der Launcher auf {host} kennt die MCP-Server {names} nicht, obwohl dort nach ihnen gesehen wurde: {refusal}'},
    'Start again': {
        'en': 'Start again',
        'de': 'Erneut starten'},
    '{name} (catalog: added at the start, asked first)': {
        'en': '{name} (catalog: added at the start, asked first)',
        'de': '{name} (Katalog: wird beim Start hinzugefügt, nach Rückfrage)'},
    'Not added on this host yet: Start adds it from its catalog after asking (or the MCP page now)': {
        'en': 'Not added on this host yet: Start adds it from its catalog after asking (or the MCP page now)',
        'de': 'Auf diesem Host noch nicht hinzugefügt: Start fügt ihn nach Rückfrage aus seinem Katalog hinzu (oder jetzt die Seite MCP-Server)'},
    'The MCP server {given}: --mcp takes the name of a server (“{name}”); its catalog ({prefix}) is chosen when it is added - give the name alone.': {
        'en': 'The MCP server {given}: --mcp takes the name of a server (“{name}”); its catalog ({prefix}) is chosen when it is added - give the name alone.',
        'de': 'Der MCP-Server {given}: --mcp nimmt den Namen eines Servers („{name}“); sein Katalog ({prefix}) wird beim Hinzufügen gewählt - geben Sie nur den Namen an.'},
    # == List fields as kind drop-down -> Add -> values (list_fields.py, 2026-11-19) ==
    'Kind of value': {
        'en': 'Kind of value',
        'de': 'Art des Werts'},
    'Add {kind}': {
        'en': 'Add {kind}',
        'de': '{kind} hinzufügen'},
    'Add what the field holds as {kind}': {
        'en': 'Add what the field holds as {kind}',
        'de': 'Das im Feld Stehende als {kind} hinzufügen'},
    'Enter adds it': {
        'en': 'Enter adds it',
        'de': 'Enter fügt es hinzu'},
    'Remove {value}': {
        'en': 'Remove {value}',
        'de': '{value} entfernen'},
    'Delete removes it': {
        'en': 'Delete removes it',
        'de': 'Entf entfernt es'},
    '{kind}: {value}\nDelete removes it; right-click: Edit, Copy': {
        'en': '{kind}: {value}\nDelete removes it; right-click: Edit, Copy',
        'de': '{kind}: {value}\nEntf entfernt es; Rechtsklick: Bearbeiten, Kopieren'},
    'Not IP:PORT or [IPv6]:PORT: {value}': {
        'en': 'Not IP:PORT or [IPv6]:PORT: {value}',
        'de': 'Nicht IP:PORT oder [IPv6]:PORT: {value}'},
    'Not a host name: {value}': {
        'en': 'Not a host name: {value}',
        'de': 'Kein Hostname: {value}'},
    'No more of this kind can be added here': {
        'en': 'No more of this kind can be added here',
        'de': 'Von dieser Art kann hier nichts mehr hinzugefügt werden'},
    'Hosts, addresses, name servers': {
        'en': 'Hosts, addresses, name servers',
        'de': 'Hosts, Adressen, Nameserver'},
    'Variables, keys, features': {
        'en': 'Variables, keys, features',
        'de': 'Variablen, Schlüssel, Funktionen'},
    'Choose the kind, type the value, Enter or Add: {kinds}': {
        'en': 'Choose the kind, type the value, Enter or Add: {kinds}',
        'de': 'Art wählen, Wert eingeben, Enter oder Hinzufügen: {kinds}'},
    'Hosts, domains, ports': {
        'en': 'Hosts, domains, ports',
        'de': 'Hosts, Domains, Ports'},
}
