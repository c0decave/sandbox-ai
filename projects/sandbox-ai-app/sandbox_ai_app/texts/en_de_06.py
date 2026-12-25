"""English and German texts of the app, part 6 of 13 (i18n.TEXTS: every entry has both). --ask in words (ask_choice.py; the web page has the same): allow asks nothing, e...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == --ask in words (ask_choice.py; the web page has the same): allow asks nothing, every question allowed ==
    'Ask me (default)': {
        'en': 'Ask me (default)',
        'de': 'Mich fragen (Standard)'},
    'Refuse without asking': {
        'en': 'Refuse without asking',
        'de': 'Ohne Frage ablehnen'},
    'Always allow everything': {
        'en': 'Always allow everything',
        'de': 'Immer alles erlauben'},
    "Nothing is asked: every question is allowed at once, for the run, and recorded in the approvals history and the connection log. What rules deny, the privacy check's blocking findings and a canary's alarm stay as they are.": {
        'en': "Nothing is asked: every question is allowed at once, for the run, and recorded in the approvals history and the connection log. What rules deny, the privacy check's blocking findings and a canary's alarm stay as they are.",
        'de': 'Es wird nichts gefragt: Jede Rückfrage wird sofort erlaubt, für den Lauf, und im Verlauf der Freigaben und im Verbindungsprotokoll verzeichnet. Was Regeln ablehnen, Funde der Datenschutzprüfung, die einen Push stoppen, und der Alarm eines Canary bleiben, wie sie sind.'},
    'asks nothing, allows every question': {
        'en': 'asks nothing, allows every question',
        'de': 'fragt nichts, erlaubt jede Rückfrage'},
    'asks nothing: every question is allowed at once': {
        'en': 'asks nothing: every question is allowed at once',
        'de': 'fragt nichts: Jede Rückfrage wird sofort erlaubt'},
    'Nothing is asked: every question is allowed at once, so any destination can be reached (each one logged)': {
        'en': 'Nothing is asked: every question is allowed at once, so any destination can be reached (each one logged)',
        'de': 'Es wird nichts gefragt: Jede Rückfrage wird sofort erlaubt, also ist jedes Ziel erreichbar (jedes wird protokolliert)'},
    'LLM server': {
        'en': 'LLM server',
        'de': 'LLM-Server'},
        'A model on your own server (sandbox-ai llm): only its address is opened, its key stays with the proxy': {
        'en': 'A model on your own server (sandbox-ai llm): only its address is opened, its key stays with the proxy',
        'de': 'Ein Modell auf Ihrem eigenen Server (sandbox-ai llm): nur seine Adresse wird geöffnet, sein Schlüssel bleibt beim Proxy'},
    'Where the logs go (hidden from the agent), and how much of what is refused they keep': {
        'en': 'Where the logs go (hidden from the agent), and how much of what is refused they keep',
        'de': 'Wohin die Protokolle gehen (vor dem Agenten verborgen) und wie viel vom Abgelehnten sie festhalten'},
    "The project's HTTP rules need the connection proxy.": {
        'en': "The project's HTTP rules need the connection proxy.",
        'de': 'Die HTTP-Regeln des Projekts brauchen den Verbindungs-Proxy.'},
    '{how} reaches the network through the VPN {vpn}: {hosts}': {
        'en': '{how} reaches the network through the VPN {vpn}: {hosts}',
        'de': '{how} erreicht das Netz über das VPN {vpn}: {hosts}'},
    'its address and port only': {
        'en': 'its address and port only',
        'de': 'nur seine Adresse und sein Port'},
    'models: {models}': {
        'en': 'models: {models}',
        'de': 'Modelle: {models}'},
    'all its models': {
        'en': 'all its models',
        'de': 'alle seine Modelle'},
    "the start's model only": {
        'en': "the start's model only",
        'de': 'nur das Modell des Starts'},
    'ask (default)': {
        'en': 'ask (default)',
        'de': 'nachfragen (Standard)'},
    'registered server': {
        'en': 'registered server',
        'de': 'registrierter Server'},
    'to fill in': {
        'en': 'to fill in',
        'de': 'auszufüllen'},
    'no network': {
        'en': 'no network',
        'de': 'kein Netz'},
    'New from preset…': {
        'en': 'New from preset…',
        'de': 'Neu aus Vorlage…'},
    'Start from a ready board - simple, or with MCP servers, VPNs, LLM servers, rules - or from a preset of yours': {
        'en': 'Start from a ready board - simple, or with MCP servers, VPNs, LLM servers, rules - or from a preset of yours',
        'de': 'Von einem fertigen Board ausgehen - einfach oder mit MCP-Servern, VPNs, LLM-Servern, Regeln - oder von einer Ihrer Vorlagen'},
    '{count} project rules': {
        'en': '{count} project rules',
        'de': '{count} Projektregeln'},
    '{count} ruleset files': {
        'en': '{count} ruleset files',
        'de': '{count} Regelwerk-Dateien'},
    'VPN {vpn} · {network}': {
        'en': 'VPN {vpn} · {network}',
        'de': 'VPN {vpn} · {network}'},
    'linked to {target}': {
        'en': 'linked to {target}',
        'de': 'verbunden mit {target}'},
    'score {score}': {
        'en': 'score {score}',
        'de': 'Wertung {score}'},
    'New from preset': {
        'en': 'New from preset',
        'de': 'Neu aus Vorlage'},
    'Search: vpn, mcp, offline, llm, gpu…': {
        'en': 'Search: vpn, mcp, offline, llm, gpu…',
        'de': 'Suchen: vpn, mcp, offline, llm, gpu…'},
    'Save the board as a preset…': {
        'en': 'Save the board as a preset…',
        'de': 'Board als Vorlage speichern…'},
    'Import…': {
        'en': 'Import…',
        'de': 'Importieren…'},
    'Add a preset from a JSON file (checked: options, servers, rules; never a secret)': {
        'en': 'Add a preset from a JSON file (checked: options, servers, rules; never a secret)',
        'de': 'Eine Vorlage aus einer JSON-Datei hinzufügen (geprüft: Optionen, Server, Regeln; nie ein Geheimnis)'},
    'Write the selected preset to a JSON file to pass on': {
        'en': 'Write the selected preset to a JSON file to pass on',
        'de': 'Die gewählte Vorlage in eine JSON-Datei zum Weitergeben schreiben'},
    'Export the preset': {
        'en': 'Export the preset',
        'de': 'Vorlage exportieren'},
    'Written: {path}': {
        'en': 'Written: {path}',
        'de': 'Geschrieben: {path}'},
    'Fill in: {name}': {
        'en': 'Fill in: {name}',
        'de': 'Ausfüllen: {name}'},
    'Fill in later': {
        'en': 'Fill in later',
        'de': 'Später ausfüllen'},
    'Create the board with every placeholder; fill them in on the board': {
        'en': 'Create the board with every placeholder; fill them in on the board',
        'de': 'Das Board mit allen Platzhaltern anlegen; sie werden auf dem Board ausgefüllt'},
    'Save the board as a preset': {
        'en': 'Save the board as a preset',
        'de': 'Board als Vorlage speichern'},
    'Category': {
        'en': 'Category',
        'de': 'Kategorie'},
    '{count} to fill in': {
        'en': '{count} to fill in',
        'de': '{count} auszufüllen'},
    'Some of your presets were left out: {problems}': {
        'en': 'Some of your presets were left out: {problems}',
        'de': 'Einige Ihrer Vorlagen wurden ausgelassen: {problems}'},
    'No preset matches': {
        'en': 'No preset matches',
        'de': 'Keine Vorlage passt'},
    'Nothing to fill in.': {
        'en': 'Nothing to fill in.',
        'de': 'Nichts auszufüllen.'},
    'Import a preset': {
        'en': 'Import a preset',
        'de': 'Vorlage importieren'},
    'Delete your preset {name}?': {
        'en': 'Delete your preset {name}?',
        'de': 'Ihre Vorlage {name} löschen?'},
    'What only you know. Left empty, a value stays a placeholder on the board (shown as a problem until it is filled in); an optional part is left out.': {
        'en': 'What only you know. Left empty, a value stays a placeholder on the board (shown as a problem until it is filled in); an optional part is left out.',
        'de': 'Was nur Sie wissen. Leer gelassen bleibt ein Wert ein Platzhalter auf dem Board (als Problem gezeigt, bis er ausgefüllt ist); ein optionaler Teil wird weggelassen.'},
    'empty: fill in later': {
        'en': 'empty: fill in later',
        'de': 'leer: später ausfüllen'},
    'None yet: “Save the board as a preset…” keeps the board shown now.': {
        'en': 'None yet: “Save the board as a preset…” keeps the board shown now.',
        'de': 'Noch keine: „Board als Vorlage speichern…“ behält das gezeigte Board.'},
    'Not saved': {
        'en': 'Not saved',
        'de': 'Nicht gespeichert'},
    'Not imported': {
        'en': 'Not imported',
        'de': 'Nicht importiert'},
    'Presets (*.json)': {
        'en': 'Presets (*.json)',
        'de': 'Vorlagen (*.json)'},
    '(optional)': {
        'en': '(optional)',
        'de': '(optional)'},
    'To fill in:': {
        'en': 'To fill in:',
        'de': 'Auszufüllen:'},
    'My presets': {
        'en': 'My presets',
        'de': 'Meine Vorlagen'},
    'easy': {
        'en': 'easy',
        'de': 'einfach'},
    'difficulty|medium': {
        'en': 'difficulty|medium',
        'de': 'mittel'},
    'advanced': {
        'en': 'advanced',
        'de': 'fortgeschritten'},
    'Simple': {
        'en': 'Simple',
        'de': 'Einfach'},
    'Development': {
        'en': 'Development',
        'de': 'Entwicklung'},
    'Research': {
        'en': 'Research',
        'de': 'Recherche'},
    'Local & remote LLM': {
        'en': 'Local & remote LLM',
        'de': 'Lokale und entfernte LLMs'},
    'Privacy & VPN': {
        'en': 'Privacy & VPN',
        'de': 'Datenschutz und VPN'},
    'Teams & policy': {
        'en': 'Teams & policy',
        'de': 'Teams und Richtlinien'},
    "No network at all: the agent works on the project's files and nothing leaves.": {
        'en': "No network at all: the agent works on the project's files and nothing leaves.",
        'de': 'Gar kein Netz: der Agent arbeitet an den Dateien des Projekts, und nichts verlässt es.'},
    "The agent's provider plus PyPI, npm and GitHub through the connection proxy; push tokens stay in the proxy.": {
        'en': "The agent's provider plus PyPI, npm and GitHub through the connection proxy; push tokens stay in the proxy.",
        'de': 'Der Anbieter des Agenten sowie PyPI, npm und GitHub über den Verbindungs-Proxy; Push-Tokens bleiben im Proxy.'},
    'Read-only review': {
        'en': 'Read-only review',
        'de': 'Review, nur lesend'},
    "The project read-only, no network but the agent's provider: for reviews and questions about code.": {
        'en': "The project read-only, no network but the agent's provider: for reviews and questions about code.",
        'de': 'Das Projekt nur lesbar, kein Netz außer dem Anbieter des Agenten: für Reviews und Fragen zum Code.'},
    'Web app with a database on this host': {
        'en': 'Web app with a database on this host',
        'de': 'Web-App mit Datenbank auf diesem Rechner'},
    "PyPI, npm and GitHub, PostgreSQL on this host's port 5432, tmux for long builds.": {
        'en': "PyPI, npm and GitHub, PostgreSQL on this host's port 5432, tmux for long builds.",
        'de': 'PyPI, npm und GitHub, PostgreSQL auf Port 5432 dieses Rechners, tmux für lange Builds.'},
    'Systems programming': {
        'en': 'Systems programming',
        'de': 'Systemprogrammierung'},
    'kernel.org, GitHub and GitLab, more memory, CPUs and processes for builds, without the default kit.': {
        'en': 'kernel.org, GitHub and GitLab, more memory, CPUs and processes for builds, without the default kit.',
        'de': 'kernel.org, GitHub und GitLab, mehr Speicher, CPUs und Prozesse für Builds, ohne das Standard-Kit.'},
    'Web research': {
        'en': 'Web research',
        'de': 'Web-Recherche'},
    'The agent searches with DuckDuckGo and reads pages through two MCP servers of the project; each page fetched is asked for.': {
        'en': 'The agent searches with DuckDuckGo and reads pages through two MCP servers of the project; each page fetched is asked for.',
        'de': 'Der Agent sucht mit DuckDuckGo und liest Seiten über zwei MCP-Server des Projekts; vor jeder abgerufenen Seite wird nachgefragt.'},
    'Browser automation': {
        'en': 'Browser automation',
        'de': 'Browser-Automatisierung'},
    'A virtual display (Xvfb) for a browser the agent drives, PyPI and npm for Playwright, and approvals for every other site.': {
        'en': 'A virtual display (Xvfb) for a browser the agent drives, PyPI and npm for Playwright, and approvals for every other site.',
        'de': 'Ein virtueller Bildschirm (Xvfb) für einen Browser, den der Agent steuert, PyPI und npm für Playwright und Freigaben für jede andere Seite.'},
    'Binary analysis, offline': {
        'en': 'Binary analysis, offline',
        'de': 'Binäranalyse, offline'},
    'Samples read-only, no network, analysis tools as MCP servers from the catalog (binwalk, YARA, capa ...).': {
        'en': 'Samples read-only, no network, analysis tools as MCP servers from the catalog (binwalk, YARA, capa ...).',
        'de': 'Proben nur lesbar, kein Netz, Analysewerkzeuge als MCP-Server aus dem Katalog (binwalk, YARA, capa ...).'},
    'Local model only': {
        'en': 'Local model only',
        'de': 'Nur ein lokales Modell'},
    'A model on this machine (Ollama, LM Studio, llama.cpp or vLLM): no cloud at all, the agent reaches nothing else.': {
        'en': 'A model on this machine (Ollama, LM Studio, llama.cpp or vLLM): no cloud at all, the agent reaches nothing else.',
        'de': 'Ein Modell auf diesem Rechner (Ollama, LM Studio, llama.cpp oder vLLM): gar keine Cloud, der Agent erreicht nichts anderes.'},
    'Remote vLLM behind Tailscale': {
        'en': 'Remote vLLM behind Tailscale',
        'de': 'Entferntes vLLM hinter Tailscale'},
    'A vLLM server in your tailnet: the sandbox runs behind the Tailscale profile and reaches only the model.': {
        'en': 'A vLLM server in your tailnet: the sandbox runs behind the Tailscale profile and reaches only the model.',
        'de': 'Ein vLLM-Server in Ihrem Tailnet: die Sandbox läuft hinter dem Tailscale-Profil und erreicht nur das Modell.'},
    'Cloud and local models (OpenCode)': {
        'en': 'Cloud and local models (OpenCode)',
        'de': 'Cloud- und lokale Modelle (OpenCode)'},
    'OpenCode with its cloud provider and a local model side by side, plus PyPI and GitHub.': {
        'en': 'OpenCode with its cloud provider and a local model side by side, plus PyPI and GitHub.',
        'de': 'OpenCode mit seinem Cloud-Anbieter und einem lokalen Modell nebeneinander, dazu PyPI und GitHub.'},
    'Everything through a WireGuard VPN': {
        'en': 'Everything through a WireGuard VPN',
        'de': 'Alles durch ein WireGuard-VPN'},
    'Every connection leaves through your WireGuard tunnel, lookups through its resolvers; a failed check stops the start.': {
        'en': 'Every connection leaves through your WireGuard tunnel, lookups through its resolvers; a failed check stops the start.',
        'de': 'Jede Verbindung geht durch Ihren WireGuard-Tunnel, Namensauflösungen über seine Resolver; eine fehlgeschlagene Prüfung stoppt den Start.'},
    'MCP servers behind different VPNs': {
        'en': 'MCP servers behind different VPNs',
        'de': 'MCP-Server hinter verschiedenen VPNs'},
    'Search through one VPN (e.g. Mullvad), page fetching through another (your own WireGuard); the agent reaches only its provider.': {
        'en': 'Search through one VPN (e.g. Mullvad), page fetching through another (your own WireGuard); the agent reaches only its provider.',
        'de': 'Suche über ein VPN (z. B. Mullvad), Seitenabruf über ein anderes (Ihr eigenes WireGuard); der Agent erreicht nur seinen Anbieter.'},
    'Tailnet-only internal services': {
        'en': 'Tailnet-only internal services',
        'de': 'Interne Dienste nur im Tailnet'},
    "Behind a Tailscale profile without exit node: the tailnet's services and names, the rest as usual.": {
        'en': "Behind a Tailscale profile without exit node: the tailnet's services and names, the rest as usual.",
        'de': 'Hinter einem Tailscale-Profil ohne Exit-Node: die Dienste und Namen des Tailnets, der Rest wie gewohnt.'},
    'Own subnet and read-only web': {
        'en': 'Own subnet and read-only web',
        'de': 'Eigenes Subnetz und nur lesendes Web'},
    'The sandbox in a network of its own, GitHub and PyPI readable, every write to the web refused by a ruleset.': {
        'en': 'The sandbox in a network of its own, GitHub and PyPI readable, every write to the web refused by a ruleset.',
        'de': 'Die Sandbox in einem eigenen Netz, GitHub und PyPI lesbar, jedes Schreiben ins Web von einem Regelwerk verweigert.'},
    'Strict rules for GitHub': {
        'en': 'Strict rules for GitHub',
        'de': 'Strenge Regeln für GitHub'},
    'GitHub with a ruleset: no gists, no issue writes, every other write asked; tokens only in the proxy.': {
        'en': 'GitHub with a ruleset: no gists, no issue writes, every other write asked; tokens only in the proxy.',
        'de': 'GitHub mit einem Regelwerk: keine Gists, keine Issue-Änderungen, bei jedem anderen Schreiben wird nachgefragt; Tokens nur im Proxy.'},
    'Long-running session': {
        'en': 'Long-running session',
        'de': 'Lang laufende Sitzung'},
    'tmux, firm limits and detailed logs for an agent that works for hours; start it as a session.': {
        'en': 'tmux, firm limits and detailed logs for an agent that works for hours; start it as a session.',
        'de': 'tmux, feste Limits und ausführliche Protokolle für einen Agenten, der stundenlang arbeitet; starten Sie ihn als Sitzung.'},
    'GPU workstation': {
        'en': 'GPU workstation',
        'de': 'GPU-Workstation'},
    'The GPU handed to the agent, generous limits, PyPI and Hugging Face for models.': {
        'en': 'The GPU handed to the agent, generous limits, PyPI and Hugging Face for models.',
        'de': 'Die GPU für den Agenten, großzügige Limits, PyPI und Hugging Face für Modelle.'},
    'Not a preset of this app (format {format}, version 1).': {
        'en': 'Not a preset of this app (format {format}, version 1).',
        'de': 'Keine Vorlage dieser App (Format {format}, Version 1).'},
    'Unknown keys in the preset: {keys}.': {
        'en': 'Unknown keys in the preset: {keys}.',
        'de': 'Unbekannte Schlüssel in der Vorlage: {keys}.'},
    'The preset holds what looks like a secret ({start}…): secrets stay in sandbox-ai secrets, a preset only names them.': {
        'en': 'The preset holds what looks like a secret ({start}…): secrets stay in sandbox-ai secrets, a preset only names them.',
        'de': 'Die Vorlage enthält etwas, das wie ein Geheimnis aussieht ({start}…): Geheimnisse bleiben in sandbox-ai secrets, eine Vorlage nennt sie nur.'},
    "A preset's id is lower-case letters, digits and -.": {
        'en': "A preset's id is lower-case letters, digits and -.",
        'de': 'Die Kennung einer Vorlage besteht aus Kleinbuchstaben, Ziffern und -.'},
    'A preset needs a title (at most 80 characters).': {
        'en': 'A preset needs a title (at most 80 characters).',
        'de': 'Eine Vorlage braucht einen Titel (höchstens 80 Zeichen).'},
    'The description is too long.': {
        'en': 'The description is too long.',
        'de': 'Die Beschreibung ist zu lang.'},
    'Unknown category {name}.': {
        'en': 'Unknown category {name}.',
        'de': 'Unbekannte Kategorie {name}.'},
    'Unknown difficulty {name}.': {
        'en': 'Unknown difficulty {name}.',
        'de': 'Unbekannter Schwierigkeitsgrad {name}.'},
    'Unknown agent {agent}.': {
        'en': 'Unknown agent {agent}.',
        'de': 'Unbekannter Agent {agent}.'},
    'The agent arguments hold what may be a secret.': {
        'en': 'The agent arguments hold what may be a secret.',
        'de': 'Die Agenten-Argumente enthalten etwas, das ein Geheimnis sein kann.'},
    'Options this sandbox-ai does not know: {options}.': {
        'en': 'Options this sandbox-ai does not know: {options}.',
        'de': 'Optionen, die dieses sandbox-ai nicht kennt: {options}.'},
    'A preset may not carry {options}: it copies a login into the sandbox or belongs to one start.': {
        'en': 'A preset may not carry {options}: it copies a login into the sandbox or belongs to one start.',
        'de': 'Eine Vorlage darf {options} nicht enthalten: es kopiert eine Anmeldung in die Sandbox oder gehört zu einem einzelnen Start.'},
    'A preset from elsewhere may not carry {options}: it is not yours - only your command line, your defaults or a preset you save yourself chooses that.': {
        'en': 'A preset from elsewhere may not carry {options}: it is not yours - only your command line, your defaults or a preset you save yourself chooses that.',
        'de': 'Eine Vorlage von anderswo darf {options} nicht enthalten: Sie ist nicht Ihre - das wählen nur Ihre Befehlszeile, Ihre Vorgaben oder eine Vorlage, die Sie selbst speichern.'},
    'A preset from elsewhere may not give the agent or its MCP servers {what}: keys and logins are not yours to pass on - give such a folder yourself, at the use.': {
        'en': 'A preset from elsewhere may not give the agent or its MCP servers {what}: keys and logins are not yours to pass on - give such a folder yourself, at the use.',
        'de': 'Eine Vorlage von anderswo darf dem Agenten oder seinen MCP-Servern {what} nicht geben: Schlüssel und Anmeldungen gehören nicht Ihnen, um sie weiterzugeben - geben Sie einen solchen Ordner selbst an, beim Verwenden.'},
    'A preset from elsewhere may not carry {options}: it lets the run past its VPN or Tor, from your own address - only you choose that, at the use.': {
        'en': 'A preset from elsewhere may not carry {options}: it lets the run past its VPN or Tor, from your own address - only you choose that, at the use.',
        'de': 'Eine Vorlage von anderswo darf {options} nicht enthalten: Es lässt den Lauf an seinem VPN oder Tor vorbei, von Ihrer eigenen Adresse aus - das wählen nur Sie, beim Verwenden.'},
    '--copy {source} copies a login into the sandbox': {
        'en': '--copy {source} copies a login into the sandbox',
        'de': '--copy {source} kopiert eine Anmeldung in die Sandbox'},
    "the MCP server {name}'s folder {path}": {
        'en': "the MCP server {name}'s folder {path}",
        'de': 'den Ordner {path} des MCP-Servers {name}'},
    "The preset's texts hold control, direction or zero-width characters: it would show as something other than it is.": {
        'en': "The preset's texts hold control, direction or zero-width characters: it would show as something other than it is.",
        'de': 'Die Texte der Vorlage enthalten Steuer-, Richtungs- oder Nullbreitenzeichen: Sie würde anders aussehen, als sie ist.'},
    'mcp_servers must be an object of at most 16 servers.': {
        'en': 'mcp_servers must be an object of at most 16 servers.',
        'de': 'mcp_servers muss ein Objekt mit höchstens 16 Servern sein.'},
    'Positions are KIND#N: [x, y].': {
        'en': 'Positions are KIND#N: [x, y].',
        'de': 'Positionen sind KIND#N: [x, y].'},
    'The file is larger than {size} KiB.': {
        'en': 'The file is larger than {size} KiB.',
        'de': 'Die Datei ist größer als {size} KiB.'},
    '{field} must be a list of texts.': {
        'en': '{field} must be a list of texts.',
        'de': '{field} muss eine Liste von Texten sein.'},
    'Not an MCP server name: {name}.': {
        'en': 'Not an MCP server name: {name}.',
        'de': 'Kein Name eines MCP-Servers: {name}.'},
    'A placeholder has a marker, a label, a hint and whether it is optional.': {
        'en': 'A placeholder has a marker, a label, a hint and whether it is optional.',
        'de': 'Ein Platzhalter hat eine Markierung, eine Bezeichnung, einen Hinweis und die Angabe, ob er optional ist.'},
    'Offline also means no provider: use it with a local model on this host, or for tools that need no model.': {
        'en': 'Offline also means no provider: use it with a local model on this host, or for tools that need no model.',
        'de': 'Offline heißt auch: kein Anbieter. Nutzen Sie es mit einem lokalen Modell auf diesem Rechner oder für Werkzeuge, die kein Modell brauchen.'},
    "Add tokens on the Git node: the token proxy adds them to Git's requests, the agent never sees them.": {
        'en': "Add tokens on the Git node: the token proxy adds them to Git's requests, the agent never sees them.",
        'de': 'Tokens fügen Sie am Git-Knoten hinzu: der Token-Proxy setzt sie in die Anfragen von Git ein, der Agent sieht sie nie.'},
    'Nothing is asked: what the options do not allow is refused at once.': {
        'en': 'Nothing is asked: what the options do not allow is refused at once.',
        'de': 'Es wird nichts nachgefragt: was die Optionen nicht erlauben, wird sofort abgelehnt.'},
    "A host port reaches this host's loopback past the sandbox's network: open only the ports of services you started for the project.": {
        'en': "A host port reaches this host's loopback past the sandbox's network: open only the ports of services you started for the project.",
        'de': 'Ein Host-Port erreicht das Loopback dieses Rechners am Netz der Sandbox vorbei: öffnen Sie nur Ports von Diensten, die Sie für das Projekt gestartet haben.'},
    'The servers run in sandboxes of their own (uvx installs them from PyPI at their first start); the agent itself reaches only its provider.': {
        'en': 'The servers run in sandboxes of their own (uvx installs them from PyPI at their first start); the agent itself reaches only its provider.',
        'de': 'Die Server laufen in eigenen Sandboxen (uvx installiert sie beim ersten Start von PyPI); der Agent selbst erreicht nur seinen Anbieter.'},
    'The fetch server reaches every web site: it has no files of yours.': {
        'en': 'The fetch server reaches every web site: it has no files of yours.',
        'de': 'Der Fetch-Server erreicht jede Website: er hat keine Ihrer Dateien.'},
    'Playwright is a candidate: `npx playwright install chromium` inside fetches the browser; approvals ask before each new site.': {
        'en': 'Playwright is a candidate: `npx playwright install chromium` inside fetches the browser; approvals ask before each new site.',
        'de': 'Playwright bietet sich an: `npx playwright install chromium` holt drinnen den Browser; vor jeder neuen Seite fragen die Freigaben nach.'},
    'Catalog servers without network run with no network at all; the samples are mounted read-only.': {
        'en': 'Catalog servers without network run with no network at all; the samples are mounted read-only.',
        'de': 'Katalog-Server ohne Netz laufen ganz ohne Netz; die Proben werden nur lesbar eingebunden.'},
    'Claude Code needs a server with the Anthropic API (Ollama, LM Studio, llama.cpp, vLLM); a generic OpenAI-compatible server works with Codex and OpenCode.': {
        'en': 'Claude Code needs a server with the Anthropic API (Ollama, LM Studio, llama.cpp, vLLM); a generic OpenAI-compatible server works with Codex and OpenCode.',
        'de': 'Claude Code braucht einen Server mit der Anthropic-API (Ollama, LM Studio, llama.cpp, vLLM); ein allgemeiner OpenAI-kompatibler Server funktioniert mit Codex und OpenCode.'},
    'An LLM server registered with --vpn brings its VPN along: the profile here must be the same.': {
        'en': 'An LLM server registered with --vpn brings its VPN along: the profile here must be the same.',
        'de': 'Ein mit --vpn registrierter LLM-Server bringt sein VPN mit: das Profil hier muss dasselbe sein.'},
    'OpenCode lists both providers; choose the model per task.': {
        'en': 'OpenCode lists both providers; choose the model per task.',
        'de': 'OpenCode listet beide Anbieter; wählen Sie das Modell je Aufgabe.'},
    "The kill switch lets nothing out but through the tunnel; the checks compare the address seen outside with this host's.": {
        'en': "The kill switch lets nothing out but through the tunnel; the checks compare the address seen outside with this host's.",
        'de': 'Der Kill-Switch lässt nichts hinaus außer durch den Tunnel; die Prüfungen vergleichen die außen gesehene Adresse mit der dieses Rechners.'},
    "Each server's kill switch lets its connections out only through its own tunnel.": {
        'en': "Each server's kill switch lets its connections out only through its own tunnel.",
        'de': 'Der Kill-Switch jedes Servers lässt dessen Verbindungen nur durch seinen eigenen Tunnel hinaus.'},
    'Without an exit node only the tailnet (100.64.0.0/10) goes through Tailscale; its ACLs apply too.': {
        'en': 'Without an exit node only the tailnet (100.64.0.0/10) goes through Tailscale; its ACLs apply too.',
        'de': 'Ohne Exit-Node geht nur das Tailnet (100.64.0.0/10) über Tailscale; dessen ACLs gelten auch.'},
    'Choose a subnet that is free on your networks; the sandbox gets .100, the gateway .2.': {
        'en': 'Choose a subnet that is free on your networks; the sandbox gets .100, the gateway .2.',
        'de': 'Wählen Sie ein Subnetz, das in Ihren Netzen frei ist; die Sandbox bekommt .100, das Gateway .2.'},
    "The ruleset is written into the project file; a ruleset of yours or the administrator's can only narrow it further.": {
        'en': "The ruleset is written into the project file; a ruleset of yours or the administrator's can only narrow it further.",
        'de': 'Das Regelwerk wird in die Projektdatei geschrieben; ein Regelwerk von Ihnen oder vom Administrator kann es nur weiter einschränken.'},
    'Start it as a session: it keeps running when the window closes.': {
        'en': 'Start it as a session: it keeps running when the window closes.',
        'de': 'Starten Sie es als Sitzung: Es läuft weiter, wenn das Fenster geschlossen wird.'},
    'A GPU weakens the isolation; CUDA or ROCm libraries come from an image variant of yours.': {
        'en': 'A GPU weakens the isolation; CUDA or ROCm libraries come from an image variant of yours.',
        'de': 'Eine GPU schwächt die Isolation; CUDA- oder ROCm-Bibliotheken kommen aus einer eigenen Image-Variante.'},
    'Not a JSON file.': {
        'en': 'Not a JSON file.',
        'de': 'Keine JSON-Datei.'},
    'Browser MCP server': {
        'en': 'Browser MCP server',
        'de': 'Browser-MCP-Server'},
    "e.g. Playwright's (npx @playwright/mcp), defined with sandbox-ai mcp": {
        'en': "e.g. Playwright's (npx @playwright/mcp), defined with sandbox-ai mcp",
        'de': 'z. B. der von Playwright (npx @playwright/mcp), mit sandbox-ai mcp definiert'},
    'Folder with the samples (read-only)': {
        'en': 'Folder with the samples (read-only)',
        'de': 'Ordner mit den Proben (nur lesbar)'},
    'MCP server that unpacks': {
        'en': 'MCP server that unpacks',
        'de': 'MCP-Server zum Entpacken'},
    'e.g. sandbox-ai mcp add hub:binwalk': {
        'en': 'e.g. sandbox-ai mcp add hub:binwalk',
        'de': 'z. B. sandbox-ai mcp add hub:binwalk'},
    'MCP server that scans': {
        'en': 'MCP server that scans',
        'de': 'MCP-Server zum Scannen'},
    'e.g. sandbox-ai mcp add hub:yara': {
        'en': 'e.g. sandbox-ai mcp add hub:yara',
        'de': 'z. B. sandbox-ai mcp add hub:yara'},
    'Local LLM server': {
        'en': 'Local LLM server',
        'de': 'Lokaler LLM-Server'},
    'sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:11434': {
        'en': 'sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:11434',
        'de': 'sandbox-ai llm add ollama --kind ollama --url http://127.0.0.1:11434'},
    'Remote LLM server': {
        'en': 'Remote LLM server',
        'de': 'Entfernter LLM-Server'},
    'sandbox-ai llm add gpu --kind vllm --url http://100.x.y.z:8000 --vpn ts': {
        'en': 'sandbox-ai llm add gpu --kind vllm --url http://100.x.y.z:8000 --vpn ts',
        'de': 'sandbox-ai llm add gpu --kind vllm --url http://100.x.y.z:8000 --vpn ts'},
    'Tailscale profile the server is reached through': {
        'en': 'Tailscale profile the server is reached through',
        'de': 'Tailscale-Profil, über das der Server erreicht wird'},
    'sandbox-ai vpn add ts --tailscale': {
        'en': 'sandbox-ai vpn add ts --tailscale',
        'de': 'sandbox-ai vpn add ts --tailscale'},
    'WireGuard profile': {
        'en': 'WireGuard profile',
        'de': 'WireGuard-Profil'},
    'sandbox-ai vpn add home --wireguard wg.conf': {
        'en': 'sandbox-ai vpn add home --wireguard wg.conf',
        'de': 'sandbox-ai vpn add home --wireguard wg.conf'},
    'VPN profile for the search server': {
        'en': 'VPN profile for the search server',
        'de': 'VPN-Profil für den Such-Server'},
    'sandbox-ai vpn add mv --mullvad': {
        'en': 'sandbox-ai vpn add mv --mullvad',
        'de': 'sandbox-ai vpn add mv --mullvad'},
    'VPN profile for the fetch server': {
        'en': 'VPN profile for the fetch server',
        'de': 'VPN-Profil für den Fetch-Server'},
    'Tailscale profile (no exit node)': {
        'en': 'Tailscale profile (no exit node)',
        'de': 'Tailscale-Profil (ohne Exit-Node)'},
    'Folder for the logs': {
        'en': 'Folder for the logs',
        'de': 'Ordner für die Protokolle'},
    'outside the workspace': {
        'en': 'outside the workspace',
        'de': 'außerhalb des Arbeitsordners'},
    'nvidia (CDI), dri (Intel/AMD) or rocm': {
        'en': 'nvidia (CDI), dri (Intel/AMD) or rocm',
        'de': 'nvidia (CDI), dri (Intel/AMD) oder rocm'},
    'Image variant with the GPU libraries': {
        'en': 'Image variant with the GPU libraries',
        'de': 'Image-Variante mit den GPU-Bibliotheken'},
    'sandbox-ai images new NAME --from AGENT': {
        'en': 'sandbox-ai images new NAME --from AGENT',
        'de': 'sandbox-ai images new NAME --from AGENT'},
    '{path} is not valid JSON.': {
        'en': '{path} is not valid JSON.',
        'de': '{path} ist kein gültiges JSON.'},
    'Preset': {
        'en': 'Preset',
        'de': 'Vorlage'},
    'A preset fills in the next pages; everything can be changed there and on the board.': {
        'en': 'A preset fills in the next pages; everything can be changed there and on the board.',
        'de': 'Eine Vorlage füllt die nächsten Seiten aus; alles lässt sich dort und auf dem Board ändern.'},
    'Gallery…': {
        'en': 'Gallery…',
        'de': 'Galerie…'},
    'Show the presets, each with a picture of its board, its score and what it needs': {
        'en': 'Show the presets, each with a picture of its board, its score and what it needs',
        'de': 'Die Vorlagen zeigen, jede mit einem Bild ihres Boards, ihrer Wertung und was sie braucht'},
    'A preset': {
        'en': 'A preset',
        'de': 'Eine Vorlage'},
    '{name} (defined in the project)': {
        'en': '{name} (defined in the project)',
        'de': '{name} (im Projekt definiert)'},
    '{name} (to fill in on the board)': {
        'en': '{name} (to fill in on the board)',
        'de': '{name} (auf dem Board auszufüllen)'},
    "The project's ruleset, written into .sandbox-ai.json (key rules)": {
        'en': "The project's ruleset, written into .sandbox-ai.json (key rules)",
        'de': 'Das Regelwerk des Projekts, in .sandbox-ai.json geschrieben (Schlüssel rules)'},
    'Project rules': {
        'en': 'Project rules',
        'de': 'Projektregeln'},
    'Other machines whose sandbox-ai this app manages over SSH, such as LXC containers; the web interface uses the same list.': {
        'en': 'Other machines whose sandbox-ai this app manages over SSH, such as LXC containers; the web interface uses the same list.',
        'de': 'Andere Rechner, deren sandbox-ai diese App über SSH verwaltet, etwa LXC-Container; die Weboberfläche nutzt dieselbe Liste.'},
    'Add a host with its SSH address, then test it: the app runs sandbox-ai there as on this computer.': {
        'en': 'Add a host with its SSH address, then test it: the app runs sandbox-ai there as on this computer.',
        'de': 'Fügen Sie einen Host mit seiner SSH-Adresse hinzu und testen Sie ihn: Die App führt sandbox-ai dort aus wie auf diesem Rechner.'},
    "Ports on this computer's loopback (a local Git server, an LLM server), reached through a relay that only you start; separated by commas or spaces": {
        'en': "Ports on this computer's loopback (a local Git server, an LLM server), reached through a relay that only you start; separated by commas or spaces",
        'de': 'Ports auf dem Loopback dieses Rechners (ein lokaler Git-Server, ein LLM-Server), erreicht über ein Relay, das nur Sie starten; durch Kommas oder Leerzeichen getrennt'},
    'Real DNS lookups (each one logged; addresses stay closed)': {
        'en': 'Real DNS lookups (each one logged; addresses stay closed)',
        'de': 'Echte DNS-Abfragen (jede protokolliert; Adressen bleiben zu)'},
    "Real DNS lookups only: the agent's lookups of any name are answered. The addresses they give stay closed: its connection to one is asked about on the Approvals page like any other, or allow the name itself under Host names (HTTPS, port 443).": {
        'en': "Real DNS lookups only: the agent's lookups of any name are answered. The addresses they give stay closed: its connection to one is asked about on the Approvals page like any other, or allow the name itself under Host names (HTTPS, port 443).",
        'de': 'Nur echte DNS-Abfragen: Die Abfragen des Agenten nach jedem Namen werden beantwortet. Die Adressen, die sie liefern, bleiben zu: Seine Verbindung zu einer wird wie jede andere auf der Seite Freigaben erfragt, oder erlauben Sie den Namen selbst unter Hostnamen (HTTPS, Port 443).'},
    'variable': {
        'en': 'variable',
        'de': 'Variable'},
    'secret': {
        'en': 'secret',
        'de': 'Geheimnis'},
    'NAME of the variable or secret, or the file': {
        'en': 'NAME of the variable or secret, or the file',
        'de': 'NAME der Variable oder des Geheimnisses, oder die Datei'},
    'Ports on this computer': {
        'en': 'Ports on this computer',
        'de': 'Ports auf diesem Rechner'},
    'DNS': {
        'en': 'DNS',
        'de': 'DNS'},
    'A typed key or password needs the name of the secret to keep it as.': {
        'en': 'A typed key or password needs the name of the secret to keep it as.',
        'de': 'Ein eingetippter Schlüssel oder ein Passwort braucht den Namen des Geheimnisses, unter dem es gespeichert wird.'},
    'Checking {name}…': {
        'en': 'Checking {name}…',
        'de': '{name} wird geprüft…'},
    'Configuration': {
        'en': 'Configuration',
        'de': 'Konfiguration'},
    'Exit node': {
        'en': 'Exit node',
        'de': 'Exit-Node'},
    'Its value': {
        'en': 'Its value',
        'de': 'Sein Wert'},
    'Keys and passwords are kept as secrets of sandbox-ai and reach only the VPN container, never the agent.': {
        'en': 'Keys and passwords are kept as secrets of sandbox-ai and reach only the VPN container, never the agent.',
        'de': 'Schlüssel und Passwörter werden als Geheimnisse von sandbox-ai gespeichert und erreichen nur den VPN-Container, nie den Agenten.'},
    'Location': {
        'en': 'Location',
        'de': 'Standort'},
    'Login server': {
        'en': 'Login server',
        'de': 'Login-Server'},
    'Mullvad (your account number)': {
        'en': 'Mullvad (your account number)',
        'de': 'Mullvad (Ihre Kontonummer)'},
    'New VPN profile': {
        'en': 'New VPN profile',
        'de': 'Neues VPN-Profil'},
    'New VPN profile…': {
        'en': 'New VPN profile…',
        'de': 'Neues VPN-Profil…'},
    'OpenVPN (an .ovpn file)': {
        'en': 'OpenVPN (an .ovpn file)',
        'de': 'OpenVPN (eine .ovpn-Datei)'},
    'Provider': {
        'en': 'Provider',
        'de': 'Anbieter'},
    'Remove the VPN profile {name}?': {
        'en': 'Remove the VPN profile {name}?',
        'de': 'Das VPN-Profil {name} entfernen?'},
    'Secret for USER:PASSWORD (optional)': {
        'en': 'Secret for USER:PASSWORD (optional)',
        'de': 'Geheimnis für BENUTZER:PASSWORT (optional)'},
    'Secret for the account number': {
        'en': 'Secret for the account number',
        'de': 'Geheimnis für die Kontonummer'},
    'Secret for the auth key (optional: else log in in a terminal)': {
        'en': 'Secret for the auth key (optional: else log in in a terminal)',
        'de': 'Geheimnis für den Auth-Key (optional: sonst Anmeldung in einem Terminal)'},
    'Tailscale or Headscale (an auth key)': {
        'en': 'Tailscale or Headscale (an auth key)',
        'de': 'Tailscale oder Headscale (ein Auth-Key)'},
    'VPN configuration': {
        'en': 'VPN configuration',
        'de': 'VPN-Konfiguration'},
    'VPN profiles (sandbox-ai vpn)': {
        'en': 'VPN profiles (sandbox-ai vpn)',
        'de': 'VPN-Profile (sandbox-ai vpn)'},
    'WireGuard (a wg-quick file: Proton, IVPN, AirVPN, your own server)': {
        'en': 'WireGuard (a wg-quick file: Proton, IVPN, AirVPN, your own server)',
        'de': 'WireGuard (eine wg-quick-Datei: Proton, IVPN, AirVPN, Ihr eigener Server)'},
    'typed here: kept as that secret (or leave it empty if it is kept already)': {
        'en': 'typed here: kept as that secret (or leave it empty if it is kept already)',
        'de': 'hier eingetippt: als dieses Geheimnis gespeichert (oder leer lassen, wenn es schon gespeichert ist)'},
    "sandbox-ai's presets (sandbox-ai presets)": {
        'en': "sandbox-ai's presets (sandbox-ai presets)",
        'de': 'Die Vorlagen von sandbox-ai (sandbox-ai presets)'},
    "The board's settings come from {path}, which is not trusted yet (another folder is chosen now): Apply writes them into {folder} and trusts them, then the start goes on there.": {
        'en': "The board's settings come from {path}, which is not trusted yet (another folder is chosen now): Apply writes them into {folder} and trusts them, then the start goes on there.",
        'de': 'Die Einstellungen des Boards stammen aus {path}, dem noch nicht vertraut wird (jetzt ist ein anderer Ordner gewählt): Übernehmen schreibt sie nach {folder} und vertraut ihnen, dann geht der Start dort weiter.'},
    '{path} is not trusted yet: the start uses what you trust now.': {
        'en': '{path} is not trusted yet: the start uses what you trust now.',
        'de': '{path} ist noch nicht vertraut: Der Start verwendet, was Sie jetzt vertrauen.'},
    '{name}: the copy was replaced while it was written; nothing was placed.': {
        'en': '{name}: the copy was replaced while it was written; nothing was placed.',
        'de': '{name}: Die Kopie wurde ersetzt, während sie geschrieben wurde; nichts wurde abgelegt.'},
    'The guide asks what matters for this part, one question at a time': {
        'en': 'The guide asks what matters for this part, one question at a time',
        'de': 'Der Guide fragt, was für dieses Teil wichtig ist, eine Frage nach der anderen'},
    'Everything that runs or is kept: one-off runs, sessions, MCP servers, with pause, resume, stop and attach; a running one gets folders, MCP servers and toolchains without a restart.': {
        'en': 'Everything that runs or is kept: one-off runs, sessions, MCP servers, with pause, resume, stop and attach; a running one gets folders, MCP servers and toolchains without a restart.',
        'de': 'Alles, was läuft oder aufbewahrt wird: einmalige Läufe, Sitzungen, MCP-Server, mit Pausieren, Fortsetzen, Stoppen und Verbinden; eine laufende bekommt Ordner, MCP-Server und Toolchains ohne Neustart.'},
    'Select a session to see its options and history.': {
        'en': 'Select a session to see its options and history.',
        'de': 'Wählen Sie eine Sitzung, um ihre Optionen und ihren Verlauf zu sehen.'},
    'Questions from running sandboxes: a connection that is not allowed waits here for your answer, once, for the run, or always.': {
        'en': 'Questions from running sandboxes: a connection that is not allowed waits here for your answer, once, for the run, or always.',
        'de': 'Rückfragen laufender Sandboxen: Eine nicht erlaubte Verbindung wartet hier auf Ihre Antwort, einmal, für den Lauf oder immer.'},
    'Leave the page open while an agent works, or let the tray tell you.': {
        'en': 'Leave the page open while an agent works, or let the tray tell you.',
        'de': 'Lassen Sie die Seite offen, während ein Agent arbeitet, oder lassen Sie sich vom Infobereich benachrichtigen.'},
    "The terminals of builds, logins and sandboxes started in the app, and every running start to attach to, however it was started. A tab's right-click menu has its session's actions.": {
        'en': "The terminals of builds, logins and sandboxes started in the app, and every running start to attach to, however it was started. A tab's right-click menu has its session's actions.",
        'de': 'Die Terminals der Builds, Anmeldungen und in der App gestarteten Sandboxen, und jeder laufende Start zum Verbinden, gleich wie er gestartet wurde. Das Kontextmenü eines Tabs hat die Aktionen seiner Sitzung.'},
    'Ctrl-b d detaches from a session; it keeps running.': {
        'en': 'Ctrl-b d detaches from a session; it keeps running.',
        'de': 'Strg-b d trennt die Verbindung zu einer Sitzung; sie läuft weiter.'},
    'Every connection the proxy saw: allowed, asked, refused, with the request and the rule that decided.': {
        'en': 'Every connection the proxy saw: allowed, asked, refused, with the request and the rule that decided.',
        'de': 'Jede Verbindung, die der Proxy sah: erlaubt, erfragt, abgelehnt, mit der Anfrage und der Regel, die entschied.'},
    'Filter by host to see what an agent reached.': {
        'en': 'Filter by host to see what an agent reached.',
        'de': 'Filtern Sie nach Host, um zu sehen, was ein Agent erreicht hat.'},
    'What happened in a run, in order: starts, tool calls, questions, connections, the taint.': {
        'en': 'What happened in a run, in order: starts, tool calls, questions, connections, the taint.',
        'de': 'Was in einem Lauf geschah, der Reihe nach: Starts, Werkzeugaufrufe, Fragen, Verbindungen, der Taint.'},
    'Pick a run to follow it from start to end.': {
        'en': 'Pick a run to follow it from start to end.',
        'de': 'Wählen Sie einen Lauf, um ihm vom Anfang bis zum Ende zu folgen.'},
    'Tokens, requests and tool calls per run and per agent.': {
        'en': 'Tokens, requests and tool calls per run and per agent.',
        'de': 'Tokens, Anfragen und Werkzeugaufrufe je Lauf und je Agent.'},
    'Compare two runs of the same project.': {
        'en': 'Compare two runs of the same project.',
        'de': 'Vergleichen Sie zwei Läufe desselben Projekts.'},
    "The files of a sandbox's HOME and workspaces, to look into and to copy in or out.": {
        'en': "The files of a sandbox's HOME and workspaces, to look into and to copy in or out.",
        'de': 'Die Dateien des HOME und der Arbeitsordner einer Sandbox, zum Hineinsehen und zum Hinein- oder Herauskopieren.'},
    'Copy a file into a running sandbox without giving it a mount.': {
        'en': 'Copy a file into a running sandbox without giving it a mount.',
        'de': 'Kopieren Sie eine Datei in eine laufende Sandbox, ohne ihr einen Mount zu geben.'},
    'Skills, agents, commands, prompts, memory templates, hooks and plugins, in kits a project uses with --kit.': {
        'en': 'Skills, agents, commands, prompts, memory templates, hooks and plugins, in kits a project uses with --kit.',
        'de': 'Skills, Agenten, Befehle, Prompts, Gedächtnis-Vorlagen, Hooks und Plugins, in Kits, die ein Projekt mit --kit nutzt.'},
    'Create a kit of your own, add a skill, and use it in the current project.': {
        'en': 'Create a kit of your own, add a skill, and use it in the current project.',
        'de': 'Legen Sie ein eigenes Kit an, fügen Sie einen Skill hinzu und nutzen Sie es im aktuellen Projekt.'},
    'MCP servers in sandboxes of their own, from your definitions and the catalogs, with their network and folders; From another host… copies one of another host here.': {
        'en': 'MCP servers in sandboxes of their own, from your definitions and the catalogs, with their network and folders; From another host… copies one of another host here.',
        'de': 'MCP-Server in eigenen Sandboxen, aus Ihren Definitionen und den Katalogen, mit ihrem Netz und ihren Ordnern; Von einem anderen Host… kopiert einen eines anderen Hosts hierher.'},
    'Add a search server from the catalog and connect it on the board.': {
        'en': 'Add a search server from the catalog and connect it on the board.',
        'de': 'Fügen Sie einen Suchserver aus dem Katalog hinzu und verbinden Sie ihn auf dem Board.'},
    "The agents' images: build, update, and extend them with packages of your own.": {
        'en': "The agents' images: build, update, and extend them with packages of your own.",
        'de': 'Die Images der Agenten: bauen, aktualisieren und um eigene Pakete erweitern.'},
    'Build the image of the agent you use, once.': {
        'en': 'Build the image of the agent you use, once.',
        'de': 'Bauen Sie einmal das Image des Agenten, den Sie nutzen.'},
    'Logins, secrets and Git tokens: kept on this computer, handed to a sandbox only when a start names them.': {
        'en': 'Logins, secrets and Git tokens: kept on this computer, handed to a sandbox only when a start names them.',
        'de': 'Anmeldungen, Geheimnisse und Git-Tokens: auf diesem Rechner gespeichert, einer Sandbox nur übergeben, wenn ein Start sie nennt.'},
    'Log in to your agent once; every sandbox gets the login from here.': {
        'en': 'Log in to your agent once; every sandbox gets the login from here.',
        'de': 'Melden Sie sich einmal bei Ihrem Agenten an; jede Sandbox bekommt die Anmeldung von hier.'},
    'What sandbox-ai needs on this computer, and whether it is there: Podman, Bubblewrap, the image, the network.': {
        'en': 'What sandbox-ai needs on this computer, and whether it is there: Podman, Bubblewrap, the image, the network.',
        'de': 'Was sandbox-ai auf diesem Rechner braucht und ob es da ist: Podman, Bubblewrap, das Image, das Netz.'},
    'Run the checks; each problem comes with what fixes it.': {
        'en': 'Run the checks; each problem comes with what fixes it.',
        'de': 'Starten Sie die Prüfungen; zu jedem Problem steht, was es behebt.'},
    'The host folder the agent works in. The first workspace is /work in the sandbox, further ones /workspaces/NAME.': {
        'en': 'The host folder the agent works in. The first workspace is /work in the sandbox, further ones /workspaces/NAME.',
        'de': 'Der Ordner des Hosts, in dem der Agent arbeitet. Der erste Arbeitsordner ist /work in der Sandbox, weitere /workspaces/NAME.'},
    'Read-only': {
        'en': 'Read-only',
        'de': 'Schreibgeschützt'},
    'The agent can read the workspaces but not change them (this holds for every workspace).': {
        'en': 'The agent can read the workspaces but not change them (this holds for every workspace).',
        'de': 'Der Agent kann die Arbeitsordner lesen, aber nicht ändern (das gilt für jeden Arbeitsordner).'},
    'What the sandbox gets in addition to its workspaces. Never a folder with keys or logins.': {
        'en': 'What the sandbox gets in addition to its workspaces. Never a folder with keys or logins.',
        'de': 'Was die Sandbox zusätzlich zu ihren Arbeitsordnern bekommt. Nie ein Ordner mit Schlüsseln oder Anmeldungen.'},
    'Where it appears: below /mnt or /opt, or in /work.': {
        'en': 'Where it appears: below /mnt or /opt, or in /work.',
        'de': 'Wo es erscheint: unter /mnt oder /opt, oder in /work.'},
    'Read-only unless the agent has to write there.': {
        'en': 'Read-only unless the agent has to write there.',
        'de': 'Schreibgeschützt, außer der Agent muss dort schreiben.'},
    'HOME of your own': {
        'en': 'HOME of your own',
        'de': 'Eigenes HOME'},
    "A folder that is the sandbox's HOME and stays. Empty: the start keeps a HOME of its own anyway.": {
        'en': "A folder that is the sandbox's HOME and stays. Empty: the start keeps a HOME of its own anyway.",
        'de': 'Ein Ordner, der das HOME der Sandbox ist und bleibt. Leer: Der Start behält ohnehin ein eigenes HOME.'},
    "The agent's login: found automatically (the login store's or this computer's), always copied, or none.": {
        'en': "The agent's login: found automatically (the login store's or this computer's), always copied, or none.",
        'de': 'Die Anmeldung des Agenten: automatisch gefunden (die des Anmeldespeichers oder dieses Rechners), immer kopiert, oder keine.'},
    'Kits by name, one per line: their skills, agents, commands and hooks join the sandbox (see the Kits & plugins page).': {
        'en': 'Kits by name, one per line: their skills, agents, commands and hooks join the sandbox (see the Kits & plugins page).',
        'de': 'Kits nach Namen, eines je Zeile: Deren Skills, Agenten, Befehle und Hooks kommen in die Sandbox (siehe die Seite Kits & Plugins).'},
    'Without the default kit': {
        'en': 'Without the default kit',
        'de': 'Ohne das Standard-Kit'},
    'Leave out the kit every sandbox gets.': {
        'en': 'Leave out the kit every sandbox gets.',
        'de': 'Das Kit weglassen, das jede Sandbox bekommt.'},
    'Without project memory': {
        'en': 'Without project memory',
        'de': 'Ohne Projektgedächtnis'},
    'The agent starts without the notes it kept for this project.': {
        'en': 'The agent starts without the notes it kept for this project.',
        'de': 'Der Agent startet ohne die Notizen, die er für dieses Projekt behalten hat.'},
    'The coding agent that runs in the sandbox.': {
        'en': 'The coding agent that runs in the sandbox.',
        'de': 'Der Coding-Agent, der in der Sandbox läuft.'},
    'Act without asking': {
        'en': 'Act without asking',
        'de': 'Ohne Rückfrage handeln'},
    'The agent no longer asks before it runs a tool. The sandbox still holds, but it acts on its own.': {
        'en': 'The agent no longer asks before it runs a tool. The sandbox still holds, but it acts on its own.',
        'de': 'Der Agent fragt nicht mehr, bevor er ein Werkzeug ausführt. Die Sandbox hält weiter, aber er handelt selbständig.'},
    'Questions': {
        'en': 'Questions',
        'de': 'Rückfragen'},
    'Ask you before a connection the options do not allow, refuse it at once, or allow every question at once without asking (each one logged).': {
        'en': 'Ask you before a connection the options do not allow, refuse it at once, or allow every question at once without asking (each one logged).',
        'de': 'Sie vor einer Verbindung fragen, die die Optionen nicht erlauben, sie sofort ablehnen oder jede Rückfrage ohne Frage sofort erlauben (jede wird protokolliert).'},
    '⚠ always allow everything': {
        'en': '⚠ always allow everything',
        'de': '⚠ immer alles erlauben'},
    'Rulesets': {
        'en': 'Rulesets',
        'de': 'Regelwerke'},
    "Files of rules, one per line: they allow, ask or deny requests, MCP tool calls and the agent's own tools.": {
        'en': "Files of rules, one per line: they allow, ask or deny requests, MCP tool calls and the agent's own tools.",
        'de': 'Regeldateien, eine je Zeile: Diese erlauben, erfragen oder verbieten Anfragen, MCP-Werkzeugaufrufe und die eigenen Werkzeuge des Agenten.'},
    'Every connection passes it: logged, asked about, pushes checked. Turn it off only if a tool cannot work with it.': {
        'en': 'Every connection passes it: logged, asked about, pushes checked. Turn it off only if a tool cannot work with it.',
        'de': 'Jede Verbindung geht durch ihn: protokolliert, erfragt, Pushes geprüft. Schalten Sie ihn nur ab, wenn ein Werkzeug nicht mit ihm arbeiten kann.'},
    'Hosts without TLS inspection': {
        'en': 'Hosts without TLS inspection',
        'de': 'Hosts ohne TLS-Prüfung'},
    'Hosts whose TLS the proxy passes through unopened, one per line (for tools that pin their certificates).': {
        'en': 'Hosts whose TLS the proxy passes through unopened, one per line (for tools that pin their certificates).',
        'de': 'Hosts, deren TLS der Proxy ungeöffnet durchlässt, einer je Zeile (für Werkzeuge, die ihre Zertifikate pinnen).'},
    'Which pushes are checked for private data before they leave.': {
        'en': 'Which pushes are checked for private data before they leave.',
        'de': 'Welche Pushes vor dem Hinausgehen auf private Daten geprüft werden.'},
    'Your name and e-mail': {
        'en': 'Your name and e-mail',
        'de': 'Ihr Name und Ihre E-Mail'},
    'Commits in the sandbox carry your Git identity.': {
        'en': 'Commits in the sandbox carry your Git identity.',
        'de': 'Commits in der Sandbox tragen Ihre Git-Identität.'},
    'Push tokens': {
        'en': 'Push tokens',
        'de': 'Push-Tokens'},
    'URL=VARIABLE, one per line: a token from your environment for that Git server.': {
        'en': 'URL=VARIABLE, one per line: a token from your environment for that Git server.',
        'de': 'URL=VARIABLE, eines je Zeile: ein Token aus Ihrer Umgebung für diesen Git-Server.'},
    'Token proxy': {
        'en': 'Token proxy',
        'de': 'Token-Proxy'},
    'The proxy adds the token to each push: the agent never sees it.': {
        'en': 'The proxy adds the token to each push: the agent never sees it.',
        'de': 'Der Proxy fügt das Token jedem Push hinzu: Der Agent sieht es nie.'},
    'The MCP server by name (the MCP servers page lists them); it runs in a sandbox of its own.': {
        'en': 'The MCP server by name (the MCP servers page lists them); it runs in a sandbox of its own.',
        'de': 'Der MCP-Server nach Namen (die Seite MCP-Server listet sie); er läuft in einer eigenen Sandbox.'},
    'A server of sandbox-ai llm, NAME or NAME:MODEL: only its address is opened.': {
        'en': 'A server of sandbox-ai llm, NAME or NAME:MODEL: only its address is opened.',
        'de': 'Ein Server von sandbox-ai llm, NAME oder NAME:MODELL: Nur seine Adresse wird geöffnet.'},
    'Further hosts the agent may reach over HTTPS, one or more per line, separated by commas or spaces.': {
        'en': 'Further hosts the agent may reach over HTTPS, one or more per line, separated by commas or spaces.',
        'de': 'Weitere Hosts, die der Agent über HTTPS erreichen darf, einer oder mehrere je Zeile, durch Kommas oder Leerzeichen getrennt.'},
    'PyPI': {
        'en': 'PyPI',
        'de': 'PyPI'},
    'GitHub': {
        'en': 'GitHub',
        'de': 'GitHub'},
    'Offline': {
        'en': 'Offline',
        'de': 'Offline'},
    "No network at all, not even the agent's provider.": {
        'en': "No network at all, not even the agent's provider.",
        'de': 'Gar kein Netz, nicht einmal der Anbieter des Agenten.'},
    'VPN profile': {
        'en': 'VPN profile',
        'de': 'VPN-Profil'},
    'A profile of sandbox-ai vpn: everything leaves through it.': {
        'en': 'A profile of sandbox-ai vpn: everything leaves through it.',
        'de': 'Ein Profil von sandbox-ai vpn: Der ganze Verkehr geht darüber hinaus.'},
    'When the check fails': {
        'en': 'When the check fails',
        'de': 'Wenn die Prüfung scheitert'},
    'Stop the start, or only warn.': {
        'en': 'Stop the start, or only warn.',
        'de': 'Den Start abbrechen oder nur warnen.'},
    'Devices': {
        'en': 'Devices',
        'de': 'Geräte'},
    'Host devices, one per line (/dev/ttyUSB0, /dev/kvm): each weakens the isolation.': {
        'en': 'Host devices, one per line (/dev/ttyUSB0, /dev/kvm): each weakens the isolation.',
        'de': 'Geräte des Hosts, eines je Zeile (/dev/ttyUSB0, /dev/kvm): Jedes schwächt die Isolation.'},
    'At most this many CPUs, e.g. 4.': {
        'en': 'At most this many CPUs, e.g. 4.',
        'de': 'Höchstens so viele CPUs, z. B. 4.'},
    'At most this many processes.': {
        'en': 'At most this many processes.',
        'de': 'Höchstens so viele Prozesse.'},
    'Virtual display': {
        'en': 'Virtual display',
        'de': 'Virtueller Bildschirm'},
    'A display for GUI programs and browsers in the sandbox.': {
        'en': 'A display for GUI programs and browsers in the sandbox.',
        'de': 'Ein Bildschirm für GUI-Programme und Browser in der Sandbox.'},
    'Watch it over VNC': {
        'en': 'Watch it over VNC',
        'de': 'Über VNC zuschauen'},
    "A folder for the display's VNC socket, to watch what happens.": {
        'en': "A folder for the display's VNC socket, to watch what happens.",
        'de': 'Ein Ordner für den VNC-Socket des Bildschirms, um zuzusehen, was geschieht.'},
    'tmux': {
        'en': 'tmux',
        'de': 'tmux'},
    'Run the agent in tmux inside the sandbox (detach and attach again).': {
        'en': 'Run the agent in tmux inside the sandbox (detach and attach again).',
        'de': 'Den Agenten in tmux in der Sandbox laufen lassen (trennen und wieder verbinden).'},
    'Where the connection logs go; the agent cannot read them.': {
        'en': 'Where the connection logs go; the agent cannot read them.',
        'de': 'Wohin die Verbindungsprotokolle gehen; der Agent kann sie nicht lesen.'},
    'More detail': {
        'en': 'More detail',
        'de': 'Mehr Einzelheiten'},
    'Keep what was refused in more detail.': {
        'en': 'Keep what was refused in more detail.',
        'de': 'Was abgelehnt wurde, ausführlicher festhalten.'},
    "Podman (containers) or Bubblewrap (the host's programs).": {
        'en': "Podman (containers) or Bubblewrap (the host's programs).",
        'de': 'Podman (Container) oder Bubblewrap (die Programme des Hosts).'},
    'Image variant': {
        'en': 'Image variant',
        'de': 'Image-Variante'},
    'An image of your own with more packages (Images page).': {
        'en': 'An image of your own with more packages (Images page).',
        'de': 'Ein eigenes Image mit mehr Paketen (Seite Images).'},
    '{what} is not set yet': {
        'en': '{what} is not set yet',
        'de': '{what} ist noch nicht gesetzt'},
    'automatic': {
        'en': 'automatic',
        'de': 'automatisch'},
    'always copy it': {
        'en': 'always copy it',
        'de': 'immer kopieren'},
    'ask me': {
        'en': 'ask me',
        'de': 'mich fragen'},
    'refuse': {
        'en': 'refuse',
        'de': 'ablehnen'},
    'to public hosts': {
        'en': 'to public hosts',
        'de': 'an öffentliche Hosts'},
    'every push': {
        'en': 'every push',
        'de': 'jeder Push'},
    'stop': {
        'en': 'stop',
        'de': 'abbrechen'},
    'warn': {
        'en': 'warn',
        'de': 'warnen'},
    'as the start decides': {
        'en': 'as the start decides',
        'de': 'wie der Start entscheidet'},
    'always': {
        'en': 'always',
        'de': 'immer'},
    'never': {
        'en': 'never',
        'de': 'nie'},
    'Set up {name}': {
        'en': 'Set up {name}',
        'de': '{name} einrichten'},
    'Back': {
        'en': 'Back',
        'de': 'Zurück'},
    'Next': {
        'en': 'Next',
        'de': 'Weiter'},
    'Close the tour': {
        'en': 'Close the tour',
        'de': 'Tour beenden'},
    'Guided tour · {number} of {count}': {
        'en': 'Guided tour · {number} of {count}',
        'de': 'Geführte Tour · {number} von {count}'},
    'Try: {what}': {
        'en': 'Try: {what}',
        'de': 'Probieren Sie: {what}'},
    'Set up: {name}': {
        'en': 'Set up: {name}',
        'de': 'Einrichten: {name}'},
    'Step {number} of {count}': {
        'en': 'Step {number} of {count}',
        'de': 'Schritt {number} von {count}'},
    'Finish': {
        'en': 'Finish',
        'de': 'Fertig'},
    '{count} question(s); each can be changed later in the inspector.': {
        'en': '{count} question(s); each can be changed later in the inspector.',
        'de': '{count} Fragen; jede lässt sich später im Inspektor ändern.'},
    'What the board still finds': {
        'en': 'What the board still finds',
        'de': 'Was das Board noch findet'},
    'Done': {
        'en': 'Done',
        'de': 'Fertig'},
    'Nothing: the node is ready.': {
        'en': 'Nothing: the node is ready.',
        'de': 'Nichts: Der Knoten ist bereit.'},
    'Help set up each new part of the board, one question at a time': {
        'en': 'Help set up each new part of the board, one question at a time',
        'de': 'Beim Einrichten jedes neuen Teils des Boards helfen, eine Frage nach der anderen'},
    'Offer the guided tour at the first start': {
        'en': 'Offer the guided tour at the first start',
        'de': 'Beim ersten Start die geführte Tour anbieten'},
    'Guided tour': {
        'en': 'Guided tour',
        'de': 'Geführte Tour'},
    'Guide': {
        'en': 'Guide',
        'de': 'Guide'},
    'Your AI agent works inside a sandbox.': {
        'en': 'Your AI agent works inside a sandbox.',
        'de': 'Ihr KI-Agent arbeitet in einer Sandbox.'},
    'Every connection passes the proxy.': {
        'en': 'Every connection passes the proxy.',
        'de': 'Jede Verbindung läuft über den Proxy.'},
    'Anything else is blocked or asks you.': {
        'en': 'Anything else is blocked or asks you.',
        'de': 'Alles andere wird gesperrt oder fragt Sie.'},
    'Let AI agents work freely. Your machine stays protected.': {
        'en': 'Let AI agents work freely. Your machine stays protected.',
        'de': 'Lassen Sie KI-Agenten frei arbeiten. Ihr Rechner bleibt geschützt.'},
    'Allow-list': {
        'en': 'Allow-list',
        'de': 'Erlaubnisliste'},
    'Allow {host}?': {
        'en': 'Allow {host}?',
        'de': '{host} erlauben?'},
    'Skip': {
        'en': 'Skip',
        'de': 'Überspringen'},
    'Watch the intro again': {
        'en': 'Watch the intro again',
        'de': 'Intro noch einmal ansehen'},
    'Press Esc to skip': {
        'en': 'Press Esc to skip',
        'de': 'Esc überspringt'},
    'Play the intro animation at start (Esc skips it)': {
        'en': 'Play the intro animation at start (Esc skips it)',
        'de': 'Beim Start die Intro-Animation zeigen (Esc überspringt sie)'},
    # the intro animations to choose from (intro_choice.py) and their texts (intro_glass/city/vault.py)
    'Intro animation': {
        'en': 'Intro animation',
        'de': 'Intro-Animation'},
    'A different one at each start': {
        'en': 'A different one at each start',
        'de': 'Bei jedem Start eine andere'},
    'Classic': {
        'en': 'Classic',
        'de': 'Klassisch'},
    'Glass cube': {
        'en': 'Glass cube',
        'de': 'Glaswürfel'},
    'Night city': {
        'en': 'Night city',
        'de': 'Nachtstadt'},
    'Vault': {
        'en': 'Vault',
        'de': 'Tresor'},
    'Your AI agent works inside the glass.': {
        'en': 'Your AI agent works inside the glass.',
        'de': 'Ihr KI-Agent arbeitet im Glas.'},
    'The only way out is the proxy.': {
        'en': 'The only way out is the proxy.',
        'de': 'Der einzige Weg hinaus ist der Proxy.'},
    'Allowed hosts pass. Others bounce off.': {
        'en': 'Allowed hosts pass. Others bounce off.',
        'de': 'Erlaubte Hosts kommen durch. Andere prallen ab.'},
    "Your agent's sandbox sits beside the internet.": {
        'en': "Your agent's sandbox sits beside the internet.",
        'de': 'Die Sandbox Ihres Agenten steht neben dem Internet.'},
    'Known hosts pass. New ones need approval.': {
        'en': 'Known hosts pass. New ones need approval.',
        'de': 'Bekannte Hosts dürfen durch. Neue brauchen Ihre Freigabe.'},
    'A stolen decoy key never leaves.': {
        'en': 'A stolen decoy key never leaves.',
        'de': 'Ein gestohlener Köder-Schlüssel kommt nie hinaus.'},
    'Run stopped': {
        'en': 'Run stopped',
        'de': 'Lauf gestoppt'},
    'Firejail: mount and PID namespaces': {
        'en': 'Firejail: mount and PID namespaces',
        'de': 'Firejail: Mount- und PID-Namespaces'},
    'Allowed hosts pass. The rest is blocked or asks you.': {
        'en': 'Allowed hosts pass. The rest is blocked or asks you.',
        'de': 'Erlaubte Hosts kommen durch. Der Rest wird gesperrt oder fragt Sie.'},
    'The walls hold. Only allowed hosts get out.': {
        'en': 'The walls hold. Only allowed hosts get out.',
        'de': 'Die Wände halten. Nur erlaubte Hosts kommen hinaus.'},
    'Allowed requests pass. A stolen key never leaves.': {
        'en': 'Allowed requests pass. A stolen key never leaves.',
        'de': 'Erlaubte Anfragen kommen durch. Ein gestohlener Schlüssel bleibt drin.'},
    'Each layer is verified. The proxy adds your key.': {
        'en': 'Each layer is verified. The proxy adds your key.',
        'de': 'Jede Schicht ist geprüft. Der Proxy fügt Ihren Schlüssel ein.'},
    'Claude Code, Codex, OpenCode and more': {
        'en': 'Claude Code, Codex, OpenCode and more',
        'de': 'Claude Code, Codex, OpenCode und mehr'},
    'Rogue script': {
        'en': 'Rogue script',
        'de': 'Schadskript'},
    'Decoy key': {
        'en': 'Decoy key',
        'de': 'Köder-Schlüssel'},
    'Each layer locks and is verified.': {
        'en': 'Each layer locks and is verified.',
        'de': 'Jede Schicht rastet ein und wird geprüft.'},
    'Every layer stops a different threat.': {
        'en': 'Every layer stops a different threat.',
        'de': 'Jede Schicht stoppt eine andere Gefahr.'},
    'The proxy adds your key outside.': {
        'en': 'The proxy adds your key outside.',
        'de': 'Ihren Schlüssel fügt der Proxy draußen ein.'},
    'Seccomp filter': {
        'en': 'Seccomp filter',
        'de': 'Seccomp-Filter'},
    'capabilities dropped, NoNewPrivs': {
        'en': 'capabilities dropped, NoNewPrivs',
        'de': 'Capabilities entzogen, NoNewPrivs'},
    'rootless Podman or Bubblewrap': {
        'en': 'rootless Podman or Bubblewrap',
        'de': 'Podman ohne Root-Rechte oder Bubblewrap'},
    'default-deny network, proxy': {
        'en': 'default-deny network, proxy',
        'de': 'Netz standardmäßig gesperrt, Proxy'},
    'agent started': {
        'en': 'agent started',
        'de': 'Agent gestartet'},
    'key added by the proxy': {
        'en': 'key added by the proxy',
        'de': 'Schlüssel vom Proxy eingefügt'},
    "Show the command-line options (--…) beside the fields' names": {
        'en': "Show the command-line options (--…) beside the fields' names",
        'de': 'Die Befehlszeilen-Optionen (--…) neben den Namen der Felder zeigen'},
    'plugin {name}': {
        'en': 'plugin {name}',
        'de': 'Plugin {name}'},
    'every tool': {
        'en': 'every tool',
        'de': 'jedes Werkzeug'},
    'Add hook': {
        'en': 'Add hook',
        'de': 'Hook hinzufügen'},
    "A script runs at the event for the tools the matcher names; a hooks.json brings its own definitions; a plugin is a module: OpenCode's .js, .mjs or .ts, OpenCode 2's and Pi's .js or .mjs. The hook runs only once you have reviewed and approved it.": {
        'en': "A script runs at the event for the tools the matcher names; a hooks.json brings its own definitions; a plugin is a module: OpenCode's .js, .mjs or .ts, OpenCode 2's and Pi's .js or .mjs. The hook runs only once you have reviewed and approved it.",
        'de': 'Ein Skript läuft beim Ereignis für die Werkzeuge, die der Matcher nennt; eine hooks.json bringt eigene Definitionen mit; ein Plugin ist ein Modul: für OpenCode .js, .mjs oder .ts, für OpenCode 2 und Pi .js oder .mjs. Der Hook läuft erst, wenn Sie ihn geprüft und freigegeben haben.'},
    'check.sh, hooks.json or plugin.js': {
        'en': 'check.sh, hooks.json or plugin.js',
        'de': 'check.sh, hooks.json oder plugin.js'},
    'File…': {
        'en': 'File…',
        'de': 'Datei…'},
    'every tool; e.g. Bash or Write|Edit': {
        'en': 'every tool; e.g. Bash or Write|Edit',
        'de': 'jedes Werkzeug; z. B. Bash oder Write|Edit'},
    'Event (a script)': {
        'en': 'Event (a script)',
        'de': 'Ereignis (ein Skript)'},
    'Matcher (a script)': {
        'en': 'Matcher (a script)',
        'de': 'Matcher (ein Skript)'},
    'Hook file': {
        'en': 'Hook file',
        'de': 'Hook-Datei'},
    'Add a hook script, a hooks.json or a plugin module (OpenCode, OpenCode 2, Pi) to the kit; it runs once approved (sandbox-ai kits add-hook)': {
        'en': 'Add a hook script, a hooks.json or a plugin module (OpenCode, OpenCode 2, Pi) to the kit; it runs once approved (sandbox-ai kits add-hook)',
        'de': 'Ein Hook-Skript, eine hooks.json oder ein Plugin-Modul (OpenCode, OpenCode 2, Pi) zum Kit hinzufügen; es läuft nach der Freigabe (sandbox-ai kits add-hook)'},
    'Review and approve hooks…': {
        'en': 'Review and approve hooks…',
        'de': 'Hooks prüfen und freigeben…'},
    'Review the hooks of {name} in the terminal, then Refresh.': {
        'en': 'Review the hooks of {name} in the terminal, then Refresh.',
        'de': 'Prüfen Sie die Hooks von {name} im Terminal, dann Neu laden.'},
    'This sandbox-ai has no kit hooks yet; update it.': {
        'en': 'This sandbox-ai has no kit hooks yet; update it.',
        'de': 'Dieses sandbox-ai kennt noch keine Kit-Hooks; aktualisieren Sie es.'},
    'The kit has no hooks.': {
        'en': 'The kit has no hooks.',
        'de': 'Das Kit hat keine Hooks.'},
    "Approve the kit's hooks in a terminal, which shows every hook and the full text of every file (sandbox-ai kits trust-hooks)": {
        'en': "Approve the kit's hooks in a terminal, which shows every hook and the full text of every file (sandbox-ai kits trust-hooks)",
        'de': 'Die Hooks des Kits in einem Terminal freigeben, das jeden Hook und den vollen Text jeder Datei zeigt (sandbox-ai kits trust-hooks)'},
    'The kit has no skills, plugins or hooks.': {
        'en': 'The kit has no skills, plugins or hooks.',
        'de': 'Das Kit hat keine Skills, Plugins oder Hooks.'},
    'hook {name} ({agent})': {
        'en': 'hook {name} ({agent})',
        'de': 'Hook {name} ({agent})'},
    'cannot run': {
        'en': 'cannot run',
        'de': 'kann nicht laufen'},
    "sandbox-ai's own skill has no hooks to approve.": {
        'en': "sandbox-ai's own skill has no hooks to approve.",
        'de': 'Der eigene Skill von sandbox-ai hat keine Hooks zum Freigeben.'},
    'hooks: {count} (not approved)': {
        'en': 'hooks: {count} (not approved)',
        'de': 'Hooks: {count} (nicht freigegeben)'},
    'hooks: {count}': {
        'en': 'hooks: {count}',
        'de': 'Hooks: {count}'},
    'approved': {
        'en': 'approved',
        'de': 'freigegeben'},
    'not approved: they do not run': {
        'en': 'not approved: they do not run',
        'de': 'nicht freigegeben: sie laufen nicht'},
    'Hooks: {count} ({state})': {
        'en': 'Hooks: {count} ({state})',
        'de': 'Hooks: {count} ({state})'},
    'Learn this area': {
        'en': 'Learn this area',
        'de': 'Diesen Bereich kennenlernen'},
    'A tour of this page: each control and how to use it': {
        'en': 'A tour of this page: each control and how to use it',
        'de': 'Eine Tour dieser Seite: jedes Bedienelement und wie man es nutzt'},
    'Tour of {area} · {number} of {count}': {
        'en': 'Tour of {area} · {number} of {count}',
        'de': 'Tour: {area} · {number} von {count}'},
    'Tour of this page': {
        'en': 'Tour of this page',
        'de': 'Tour dieser Seite'},
    'Area tours': {
        'en': 'Area tours',
        'de': 'Bereichs-Touren'},
    'Tour of this area': {
        'en': 'Tour of this area',
        'de': 'Tour dieses Bereichs'},
    'Only icons': {
        'en': 'Only icons',
        'de': 'Nur Symbole'},
    'Fold all sections': {
        'en': 'Fold all sections',
        'de': 'Alle Abschnitte einklappen'},
    'Unfold all sections': {
        'en': 'Unfold all sections',
        'de': 'Alle Abschnitte ausklappen'},
    'Show the page titles': {
        'en': 'Show the page titles',
        'de': 'Seitentitel zeigen'},
    'Only icons: more room for the pages': {
        'en': 'Only icons: more room for the pages',
        'de': 'Nur Symbole: mehr Platz für die Seiten'},
    'Navigation': {
        'en': 'Navigation',
        'de': 'Navigation'},
    'Effort': {
        'en': 'Effort',
        'de': 'Effort'},
    '{agent} sets its effort per model in its own configuration': {
        'en': '{agent} sets its effort per model in its own configuration',
        'de': '{agent} stellt den Effort pro Modell in seiner eigenen Konfiguration ein'},
    "The agent's model: pick one it knows (grouped by provider; typing filters them) or type another (Codex: its model name, OpenCode: provider/model); empty: its default.": {
        'en': "The agent's model: pick one it knows (grouped by provider; typing filters them) or type another (Codex: its model name, OpenCode: provider/model); empty: its default.",
        'de': 'Das Modell des Agenten: eines wählen, das er kennt (nach Anbieter gruppiert; Tippen filtert sie), oder ein anderes eingeben (Codex: sein Modellname, OpenCode: anbieter/modell); leer: seine Vorgabe.'},
    "How hard the agent thinks (the choices list the levels the chosen model takes, or the agent's for a model it does not list); empty: its default. OpenCode, OpenCode 2, DSH and Letta Code set it per model in their own configuration.": {
        'en': "How hard the agent thinks (the choices list the levels the chosen model takes, or the agent's for a model it does not list); empty: its default. OpenCode, OpenCode 2, DSH and Letta Code set it per model in their own configuration.",
        'de': 'Wie gründlich der Agent denkt (die Auswahl nennt die Stufen, die das gewählte Modell nimmt, oder die des Agenten für ein Modell, das er nicht aufführt); leer: seine Vorgabe. OpenCode, OpenCode 2, DSH und Letta Code stellen es pro Modell in ihrer eigenen Konfiguration ein.'},
    'The effort {level} was reset: {model} does not take it (Undo brings it back).': {
        'en': 'The effort {level} was reset: {model} does not take it (Undo brings it back).',
        'de': 'Der Effort {level} wurde zurückgesetzt: {model} nimmt ihn nicht (Rückgängig holt ihn zurück).'},
    'The effort {level} was reset: {model} does not take it.': {
        'en': 'The effort {level} was reset: {model} does not take it.',
        'de': 'Der Effort {level} wurde zurückgesetzt: {model} nimmt ihn nicht.'},
    "the agent's default ({level} for this model)": {
        'en': "the agent's default ({level} for this model)",
        'de': 'die Vorgabe des Agenten ({level} für dieses Modell)'},
    '{level} (not taken by this model)': {
        'en': '{level} (not taken by this model)',
        'de': '{level} (nimmt dieses Modell nicht)'},
    "the agent's default model": {
        'en': "the agent's default model",
        'de': 'das Standardmodell des Agenten'},
    'passed as --effort; the levels {model} takes': {
        'en': 'passed as --effort; the levels {model} takes',
        'de': 'als --effort übergeben; die Stufen, die {model} nimmt'},
    "passed as --effort; the agent's levels": {
        'en': "passed as --effort; the agent's levels",
        'de': 'als --effort übergeben; die Stufen des Agenten'},
    '--effort for {model} in {agent} is one of {levels}: {effort}': {
        'en': '--effort for {model} in {agent} is one of {levels}: {effort}',
        'de': '--effort für {model} in {agent} ist eines von {levels}: {effort}'},
    '--effort: {model} has no effort levels in {agent}; start without --effort': {
        'en': '--effort: {model} has no effort levels in {agent}; start without --effort',
        'de': '--effort: {model} hat in {agent} keine Effort-Stufen; starten Sie ohne --effort'},
    "{model} is not in the known list of {agent}'s models (sandbox-ai models --agent {name}): it is passed on as it is": {
        'en': "{model} is not in the known list of {agent}'s models (sandbox-ai models --agent {name}): it is passed on as it is",
        'de': '{model} steht nicht in der bekannten Liste der Modelle von {agent} (sandbox-ai models --agent {name}): Es wird so weitergegeben, wie es ist'},
    'Checked {date}: {source}': {
        'en': 'Checked {date}: {source}',
        'de': 'Geprüft am {date}: {source}'},
    "Effort: the agent's own levels": {
        'en': "Effort: the agent's own levels",
        'de': 'Effort: die eigenen Stufen des Agenten'},
    'Effort: none': {
        'en': 'Effort: none',
        'de': 'Effort: keiner'},
    'Effort: {levels}': {
        'en': 'Effort: {levels}',
        'de': 'Effort: {levels}'},
    'Context: {tokens} tokens': {
        'en': 'Context: {tokens} tokens',
        'de': 'Kontext: {tokens} Tokens'},
    'Fetched by the agent on this computer': {
        'en': 'Fetched by the agent on this computer',
        'de': 'Vom Agenten auf diesem Rechner geholt'},
    '(default {level})': {
        'en': '(default {level})',
        'de': '(Vorgabe {level})'},
    'Reload catalogs': {
        'en': 'Reload catalogs',
        'de': 'Kataloge neu laden'},
    'The catalogs load by themselves when the page is first shown; this fetches them again': {
        'en': 'The catalogs load by themselves when the page is first shown; this fetches them again',
        'de': 'Die Kataloge laden von selbst, wenn die Seite zum ersten Mal gezeigt wird; dies holt sie erneut'},
    'Loading the catalogs…': {
        'en': 'Loading the catalogs…',
        'de': 'Die Kataloge werden geladen…'},
    '{count} entries': {
        'en': '{count} entries',
        'de': '{count} Einträge'},
    '{count} CPUs': {
        'en': '{count} CPUs',
        'de': '{count} CPUs'},
    '{example} (this computer: {have})': {
        'en': '{example} (this computer: {have})',
        'de': '{example} (dieser Rechner: {have})'},
    '/dev/ttyUSB0, /dev/kvm, usb:VENDOR:PRODUCT … one per line': {
        'en': '/dev/ttyUSB0, /dev/kvm, usb:VENDOR:PRODUCT … one per line',
        'de': '/dev/ttyUSB0, /dev/kvm, usb:HERSTELLER:PRODUKT … eines pro Zeile'},
    'No devices found on this computer': {
        'en': 'No devices found on this computer',
        'de': 'Keine Geräte auf diesem Rechner gefunden'},
    'Add a device this computer has': {
        'en': 'Add a device this computer has',
        'de': 'Ein Gerät dieses Rechners hinzufügen'},
    'not found on this computer': {
        'en': 'not found on this computer',
        'de': 'auf diesem Rechner nicht gefunden'},
    'This computer has: {devices}': {
        'en': 'This computer has: {devices}',
        'de': 'Dieser Rechner hat: {devices}'},
    'USB serial': {
        'en': 'USB serial',
        'de': 'USB-seriell'},
    'USB serial (CDC ACM)': {
        'en': 'USB serial (CDC ACM)',
        'de': 'USB-seriell (CDC ACM)'},
    'serial': {
        'en': 'serial',
        'de': 'seriell'},
    'KVM (virtual machines)': {
        'en': 'KVM (virtual machines)',
        'de': 'KVM (virtuelle Maschinen)'},
    'camera / video': {
        'en': 'camera / video',
        'de': 'Kamera / Video'},
    'HID': {
        'en': 'HID',
        'de': 'HID'},
    'I²C bus': {
        'en': 'I²C bus',
        'de': 'I²C-Bus'},
    'SPI': {
        'en': 'SPI',
        'de': 'SPI'},
    'GPIO': {
        'en': 'GPIO',
        'de': 'GPIO'},
    'all USB devices': {
        'en': 'all USB devices',
        'de': 'alle USB-Geräte'},
    'TUN/TAP': {
        'en': 'TUN/TAP',
        'de': 'TUN/TAP'},
    'FUSE': {
        'en': 'FUSE',
        'de': 'FUSE'},
    'Local Gitea': {
        'en': 'Local Gitea',
        'de': 'Lokales Gitea'},
    'A row for {url}, its token from the stored secret {name}': {
        'en': 'A row for {url}, its token from the stored secret {name}',
        'de': 'Eine Zeile für {url}, das Token aus dem gespeicherten Geheimnis {name}'},
    'How a token gets here: keep it once with  sandbox-ai secrets set GH_PUSH  (it reads it from standard input; on a desktop without a keyring: SANDBOX_AI_SECRETS=file sandbox-ai secrets set GH_PUSH), then choose "stored secret" and its name. Better still for every project: sandbox-ai git-logins add https://github.com --secret GH_PUSH (the proxy adds it, no token in any sandbox). Publishing to PyPI, npm, crates.io: sandbox-ai publish-logins add pypi --secret PYPI_TOKEN, then start with --publish pypi. Several accounts: sandbox-ai identities, then --identity NAME.': {
        'en': 'How a token gets here: keep it once with  sandbox-ai secrets set GH_PUSH  (it reads it from standard input; on a desktop without a keyring: SANDBOX_AI_SECRETS=file sandbox-ai secrets set GH_PUSH), then choose "stored secret" and its name. Better still for every project: sandbox-ai git-logins add https://github.com --secret GH_PUSH (the proxy adds it, no token in any sandbox). Publishing to PyPI, npm, crates.io: sandbox-ai publish-logins add pypi --secret PYPI_TOKEN, then start with --publish pypi. Several accounts: sandbox-ai identities, then --identity NAME.',
        'de': 'So kommt ein Token hierher: Speichern Sie es einmal mit  sandbox-ai secrets set GH_PUSH  (es liest es von der Standardeingabe; auf einem Desktop ohne Schlüsselbund: SANDBOX_AI_SECRETS=file sandbox-ai secrets set GH_PUSH), dann wählen Sie „gespeichertes Geheimnis“ und seinen Namen. Noch besser für jedes Projekt: sandbox-ai git-logins add https://github.com --secret GH_PUSH (der Proxy fügt es ein, kein Token in einer Sandbox). Veröffentlichen bei PyPI, npm, crates.io: sandbox-ai publish-logins add pypi --secret PYPI_TOKEN, dann mit --publish pypi starten. Mehrere Konten: sandbox-ai identities, dann --identity NAME.'},
    'GH_TOKEN  (a variable of the shell the app was started from)': {
        'en': 'GH_TOKEN  (a variable of the shell the app was started from)',
        'de': 'GH_TOKEN  (eine Variable der Shell, aus der die App gestartet wurde)'},
    'GH_PUSH  (sandbox-ai secrets set GH_PUSH)': {
        'en': 'GH_PUSH  (sandbox-ai secrets set GH_PUSH)',
        'de': 'GH_PUSH  (sandbox-ai secrets set GH_PUSH)'},
    'ghp_…  (kept in sandbox-ai secrets, never in the project file)': {
        'en': 'ghp_…  (kept in sandbox-ai secrets, never in the project file)',
        'de': 'ghp_…  (in den Geheimnissen von sandbox-ai gespeichert, nie in der Projektdatei)'},
    '/home/you/.config/tokens/github  (one line, mode 0600)': {
        'en': '/home/you/.config/tokens/github  (one line, mode 0600)',
        'de': '/home/sie/.config/tokens/github  (eine Zeile, Modus 0600)'},
    'Kept secrets: {names}': {
        'en': 'Kept secrets: {names}',
        'de': 'Gespeicherte Geheimnisse: {names}'},
    'none yet': {
        'en': 'none yet',
        'de': 'noch keine'},
    'Copy all': {
        'en': 'Copy all',
        'de': 'Alles kopieren'},
    "The model of the LLM server {name} (--llm {name}:MODEL); the agent's own models are not used with a server": {
        'en': "The model of the LLM server {name} (--llm {name}:MODEL); the agent's own models are not used with a server",
        'de': 'Das Modell des LLM-Servers {name} (--llm {name}:MODELL); die eigenen Modelle des Agenten gelten mit einem Server nicht'},
    '{model} (named with the server)': {
        'en': '{model} (named with the server)',
        'de': '{model} (mit dem Server angegeben)'},
    '{model} (the default model of {name})': {
        'en': '{model} (the default model of {name})',
        'de': '{model} (das voreingestellte Modell von {name})'},
    '{model} (the only model of {name})': {
        'en': '{model} (the only model of {name})',
        'de': '{model} (das einzige Modell von {name})'},
    'the default model of {name} (the server decides; choose NAME:MODEL to name one)': {
        'en': 'the default model of {name} (the server decides; choose NAME:MODEL to name one)',
        'de': 'das Standardmodell von {name} (der Server entscheidet; wählen Sie NAME:MODELL, um eines festzulegen)'},
    'Fill in “{label}” in the part {where}: {what}.': {
        'en': 'Fill in “{label}” in the part {where}: {what}.',
        'de': '„{label}“ im Teil {where} ausfüllen: {what}.'},
    "Fill in “{label}” in the agent's task (Agent arguments): {what}.": {
        'en': "Fill in “{label}” in the agent's task (Agent arguments): {what}.",
        'de': '„{label}“ in der Aufgabe des Agenten (Agent-Argumente) ausfüllen: {what}.'},
    "Fill in “{label}” in the start's options: {what}.": {
        'en': "Fill in “{label}” in the start's options: {what}.",
        'de': '„{label}“ in den Optionen des Starts ausfüllen: {what}.'},
    'To fill in: {names}. Start asks for them; the parts are outlined in red.': {
        'en': 'To fill in: {names}. Start asks for them; the parts are outlined in red.',
        'de': 'Auszufüllen: {names}. Start fragt danach; die Teile sind rot umrandet.'},
    'the board': {
        'en': 'the board',
        'de': 'das Board'},
    'Fill in': {
        'en': 'Fill in',
        'de': 'Ausfüllen'},
    'identity': {
        'en': 'identity',
        'de': 'Identität'},
    'image variant': {
        'en': 'image variant',
        'de': 'Image-Variante'},
    'Made for the start: {list}.': {
        'en': 'Made for the start: {list}.',
        'de': 'Für den Start angelegt: {list}.'},
    'Image variant {names}: no recipe of that name - make it on the Images page (sandbox-ai images new NAME --from {agent}).': {
        'en': 'Image variant {names}: no recipe of that name - make it on the Images page (sandbox-ai images new NAME --from {agent}).',
        'de': 'Image-Variante {names}: kein Rezept dieses Namens - legen Sie sie auf der Seite Images an (sandbox-ai images new NAME --from {agent}).'},
    'VPN profile {name}': {
        'en': 'VPN profile {name}',
        'de': 'VPN-Profil {name}'},
    'This start goes through the VPN profile {name}, which is not on {host}. A Tor profile needs nothing filled in and is made now; another kind (WireGuard, OpenVPN, Mullvad, Tailscale) needs its keys or login, under Credentials › VPN.': {
        'en': 'This start goes through the VPN profile {name}, which is not on {host}. A Tor profile needs nothing filled in and is made now; another kind (WireGuard, OpenVPN, Mullvad, Tailscale) needs its keys or login, under Credentials › VPN.',
        'de': 'Dieser Start geht über das VPN-Profil {name}, das es auf {host} nicht gibt. Ein Tor-Profil braucht keine Angaben und wird jetzt angelegt; eine andere Art (WireGuard, OpenVPN, Mullvad, Tailscale) braucht ihre Schlüssel oder ihre Anmeldung, unter Zugangsdaten › VPN.'},
    'Make a Tor profile': {
        'en': 'Make a Tor profile',
        'de': 'Tor-Profil anlegen'},
    'I make it under Credentials › VPN': {
        'en': 'I make it under Credentials › VPN',
        'de': 'Ich lege es unter Zugangsdaten › VPN an'},
    'VPN profile {names}: make it under Credentials › VPN (it needs its keys or login), then start again.': {
        'en': 'VPN profile {names}: make it under Credentials › VPN (it needs its keys or login), then start again.',
        'de': 'VPN-Profil {names}: Legen Sie es unter Zugangsdaten › VPN an (es braucht seine Schlüssel oder seine Anmeldung), dann starten Sie erneut.'},
    'Image variant {names}: not built (sandbox-ai build --variant NAME).': {
        'en': 'Image variant {names}: not built (sandbox-ai build --variant NAME).',
        'de': 'Image-Variante {names}: nicht gebaut (sandbox-ai build --variant NAME).'},
    'MCP servers {names}: not added (the MCP page adds them from a catalog).': {
        'en': 'MCP servers {names}: not added (the MCP page adds them from a catalog).',
        'de': 'MCP-Server {names}: nicht hinzugefügt (die Seite MCP fügt sie aus einem Katalog hinzu).'},
    'built': {
        'en': 'built',
        'de': 'gebaut'},
    'This start needs the image variant {names}{made}. Build it now? It takes some minutes and room on the disk; the output goes to the log window, and the start goes on when it is built.': {
        'en': 'This start needs the image variant {names}{made}. Build it now? It takes some minutes and room on the disk; the output goes to the log window, and the start goes on when it is built.',
        'de': 'Dieser Start braucht die Image-Variante {names}{made}. Jetzt bauen? Das dauert einige Minuten und braucht Platz auf der Platte; die Ausgabe geht ins Protokollfenster, und der Start geht weiter, sobald sie gebaut ist.'},
    'This start uses the MCP servers {names}, which are not added on {host}. Add them from their catalogs now (their images are pulled)?': {
        'en': 'This start uses the MCP servers {names}, which are not added on {host}. Add them from their catalogs now (their images are pulled)?',
        'de': 'Dieser Start nutzt die MCP-Server {names}, die auf {host} nicht hinzugefügt sind. Jetzt aus ihren Katalogen hinzufügen (ihre Images werden geladen)?'},
    'This start uses the MCP servers {names}, which are not added on this computer. Add them from their catalogs now (their images are pulled)?': {
        'en': 'This start uses the MCP servers {names}, which are not added on this computer. Add them from their catalogs now (their images are pulled)?',
        'de': 'Dieser Start nutzt die MCP-Server {names}, die auf diesem Rechner nicht hinzugefügt sind. Jetzt aus ihren Katalogen hinzufügen (ihre Images werden geladen)?'},
    'Not everything could be made (the log window has the output):': {
        'en': 'Not everything could be made (the log window has the output):',
        'de': 'Nicht alles ließ sich anlegen (das Protokollfenster hat die Ausgabe):'},
    ' (made from its recipe first)': {
        'en': ' (made from its recipe first)',
        'de': ' (zuerst aus ihrem Rezept angelegt)'},
    'Preparing the start': {
        'en': 'Preparing the start',
        'de': 'Der Start wird vorbereitet'},
    'building the image variant {name}': {
        'en': 'building the image variant {name}',
        'de': 'die Image-Variante {name} wird gebaut'},
    'see the terminal tab Preparing the start (exit status {status})': {
        'en': 'see the terminal tab Preparing the start (exit status {status})',
        'de': 'siehe den Terminal-Tab Der Start wird vorbereitet (Exit-Status {status})'},
    'A dialog of this page is open: answer it first': {
        'en': 'A dialog of this page is open: answer it first',
        'de': 'Ein Dialog dieser Seite ist offen: Beantworten Sie ihn zuerst'},
    'image variant {name} (made and built: some minutes)': {
        'en': 'image variant {name} (made and built: some minutes)',
        'de': 'Image-Variante {name} (angelegt und gebaut: einige Minuten)'},
    'image variant {name}': {
        'en': 'image variant {name}',
        'de': 'Image-Variante {name}'},
    'Tor profile {name}': {
        'en': 'Tor profile {name}',
        'de': 'Tor-Profil {name}'},
    'Preparing what the start needs: {list}.': {
        'en': 'Preparing what the start needs: {list}.',
        'de': 'Was der Start braucht, wird vorbereitet: {list}.'},
    'A notification says when it is done.': {
        'en': 'A notification says when it is done.',
        'de': 'Eine Benachrichtigung sagt, wenn es fertig ist.'},
    'The notes here say when it is done.': {
        'en': 'The notes here say when it is done.',
        'de': 'Die Hinweise hier sagen, wenn es fertig ist.'},
    "RUN steps may use this computer's network (outside the sandbox's firewall, VPN and Tor)": {
        'en': "RUN steps may use this computer's network (outside the sandbox's firewall, VPN and Tor)",
        'de': 'RUN-Schritte dürfen das Netzwerk dieses Rechners nutzen (außerhalb von Firewall, VPN und Tor der Sandbox)'},
    'I reviewed this agent-written Containerfile and every file it copies: build it anyway': {
        'en': 'I reviewed this agent-written Containerfile and every file it copies: build it anyway',
        'de': 'Ich habe dieses von einem Agenten geschriebene Containerfile und jede Datei, die es kopiert, geprüft: trotzdem bauen'},
    'Written where a sandbox can write: {why}. An agent could have changed it, and its build runs on this computer. Review the Containerfile and every file it copies - or copy them to a folder of your own.': {
        'en': 'Written where a sandbox can write: {why}. An agent could have changed it, and its build runs on this computer. Review the Containerfile and every file it copies - or copy them to a folder of your own.',
        'de': 'Dort geschrieben, wo eine Sandbox schreiben kann: {why}. Ein Agent könnte es geändert haben, und sein Bau läuft auf diesem Rechner. Prüfen Sie das Containerfile und jede Datei, die es kopiert - oder kopieren Sie sie in einen eigenen Ordner.'},
    "Off (the default): its RUN steps have no network. On: they reach the network from this computer directly - not through the sandbox's firewall, proxy, VPN or Tor; a Containerfile written by an agent could send out what it reads.": {
        'en': "Off (the default): its RUN steps have no network. On: they reach the network from this computer directly - not through the sandbox's firewall, proxy, VPN or Tor; a Containerfile written by an agent could send out what it reads.",
        'de': 'Aus (Standard): Seine RUN-Schritte haben kein Netzwerk. An: Sie erreichen das Netzwerk direkt von diesem Rechner aus - nicht durch Firewall, Proxy, VPN oder Tor der Sandbox; ein von einem Agenten geschriebenes Containerfile könnte hinausschicken, was es liest.'},
    "Its RUN steps had no network: if they need it (packages downloaded), tick “RUN steps may use this computer's network” and build again.": {
        'en': "Its RUN steps had no network: if they need it (packages downloaded), tick “RUN steps may use this computer's network” and build again.",
        'de': 'Seine RUN-Schritte hatten kein Netzwerk: Wenn sie es brauchen (Pakete laden), haken Sie „RUN-Schritte dürfen das Netzwerk dieses Rechners nutzen“ an und bauen Sie erneut.'},
    'The Containerfile or its context lies where a sandbox can write: review them, then tick “I reviewed this agent-written Containerfile” (shown for such a file) - or copy them to a folder of your own.': {
        'en': 'The Containerfile or its context lies where a sandbox can write: review them, then tick “I reviewed this agent-written Containerfile” (shown for such a file) - or copy them to a folder of your own.',
        'de': 'Das Containerfile oder sein Kontext liegt dort, wo eine Sandbox schreiben kann: Prüfen Sie sie, dann haken Sie „Ich habe dieses von einem Agenten geschriebene Containerfile geprüft“ an (für eine solche Datei angezeigt) - oder kopieren Sie sie in einen eigenen Ordner.'},
    'Not everything could be made for the start.': {
        'en': 'Not everything could be made for the start.',
        'de': 'Nicht alles für den Start ließ sich anlegen.'},
    'Own window': {
        'en': 'Own window',
        'de': 'Eigenes Fenster'},
    'The log in a window of its own, usable while a dialog is open (Ctrl+Shift+L)': {
        'en': 'The log in a window of its own, usable while a dialog is open (Ctrl+Shift+L)',
        'de': 'Das Protokoll in einem eigenen Fenster, auch bedienbar, während ein Dialog offen ist (Strg+Umschalt+L)'},
    # == usage limits: what is left (0.2.83) ==
    '{label}: {percent} % left': {
        'en': '{label}: {percent} % left',
        'de': '{label}: noch {percent} %'},
    'Show the share used': {
        'en': 'Show the share used',
        'de': 'Den verbrauchten Anteil zeigen'},
    'Off (the default): the bars and lines say what is left of each window. On: the share used. The colour follows what is left: green, orange at 30 % left or less, red at 5 % or less.': {
        'en': 'Off (the default): the bars and lines say what is left of each window. On: the share used. The colour follows what is left: green, orange at 30 % left or less, red at 5 % or less.',
        'de': 'Aus (Standard): Balken und Zeilen zeigen, was von jedem Fenster noch übrig ist. An: den verbrauchten Anteil. Die Farbe folgt dem Rest: grün, orange ab 30 % Rest, rot ab 5 % Rest.'},
}
