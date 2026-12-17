"""English and German texts of the app, part 3 of 13 (i18n.TEXTS: every entry has both). end of the parity block...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == end of the parity block ==
    # the start/host parity work (ui.py: Start page host, Resume with, stop --wait, net keep and nameservers, MCP on a
    # host, privacy check table, version details, update --version, demo device; board_view.py, preset_gallery.py,
    # hosts_page.py)
    'Where it runs: this machine, or a host of sandbox-ai hosts (over SSH)': {
        'en': 'Where it runs: this machine, or a host of sandbox-ai hosts (over SSH)',
        'de': 'Wo es läuft: dieser Rechner oder ein Host von sandbox-ai hosts (über SSH)'},
    'Apply writes the project file on this machine; on {host} the board starts as it is (--no-config)': {
        'en': 'Apply writes the project file on this machine; on {host} the board starts as it is (--no-config)',
        'de': 'Übernehmen schreibt die Projektdatei auf diesem Rechner; auf {host} startet das Board so, wie es ist (--no-config)'},
    "The board uses MCP servers the project defines ({names}): the launcher knows them only from the project's trusted .sandbox-ai.json, which Apply writes on this machine. On {host}, use MCP servers registered there (sandbox-ai mcp list).": {
        'en': "The board uses MCP servers the project defines ({names}): the launcher knows them only from the project's trusted .sandbox-ai.json, which Apply writes on this machine. On {host}, use MCP servers registered there (sandbox-ai mcp list).",
        'de': 'Das Board nutzt MCP-Server, die das Projekt definiert ({names}): Der Launcher kennt sie nur aus der vertrauten .sandbox-ai.json des Projekts, die Übernehmen auf diesem Rechner schreibt. Auf {host} die dort eingetragenen MCP-Server nutzen (sandbox-ai mcp list).'},
    'Its options could not be read: {error}': {
        'en': 'Its options could not be read: {error}',
        'de': 'Seine Optionen konnten nicht gelesen werden: {error}'},
    'The sandbox-ai on {host} does not know these options: {list}. Take them off the board, or update sandbox-ai there.': {
        'en': 'The sandbox-ai on {host} does not know these options: {list}. Take them off the board, or update sandbox-ai there.',
        'de': 'Das sandbox-ai auf {host} kennt diese Optionen nicht: {list}. Nehmen Sie sie vom Board, oder aktualisieren Sie sandbox-ai dort.'},
    '/opt/sandbox-ai/bin/sandbox-ai (optional)': {
        'en': '/opt/sandbox-ai/bin/sandbox-ai (optional)',
        'de': '/opt/sandbox-ai/bin/sandbox-ai (optional)'},
    "sandbox-ai's path there, if it is not on the PATH or in ~/.local/bin (--command)": {
        'en': "sandbox-ai's path there, if it is not on the PATH or in ~/.local/bin (--command)",
        'de': 'Der Pfad von sandbox-ai dort, falls es nicht im PATH oder in ~/.local/bin liegt (--command)'},
    'sandbox-ai there': {
        'en': 'sandbox-ai there',
        'de': 'sandbox-ai dort'},
    'Which backend the host is checked for (sandbox-ai doctor --backend)': {
        'en': 'Which backend the host is checked for (sandbox-ai doctor --backend)',
        'de': 'Für welches Backend der Host geprüft wird (sandbox-ai doctor --backend)'},
    'Run sandbox-ai doctor on the host, for the backend chosen': {
        'en': 'Run sandbox-ai doctor on the host, for the backend chosen',
        'de': 'sandbox-ai doctor auf dem Host ausführen, für das gewählte Backend'},
    'Check the host': {
        'en': 'Check the host',
        'de': 'Den Host prüfen'},
    'Checking {host} for {backend}…': {
        'en': 'Checking {host} for {backend}…',
        'de': '{host} wird für {backend} geprüft…'},
    "sandbox-ai's path there is an absolute path, e.g. /opt/sandbox-ai/bin/sandbox-ai.": {
        'en': "sandbox-ai's path there is an absolute path, e.g. /opt/sandbox-ai/bin/sandbox-ai.",
        'de': 'Der Pfad von sandbox-ai dort ist ein absoluter Pfad, z. B. /opt/sandbox-ai/bin/sandbox-ai.'},
    '{host}: checked for {backend}': {
        'en': '{host}: checked for {backend}',
        'de': '{host}: für {backend} geprüft'},
    'Start the emulated device': {
        'en': 'Start the emulated device',
        'de': 'Das emulierte Gerät starten'},
    'sandbox-ai demo-device start: the emulated serial device this preset practises on (port 4000), on the host the board starts on': {
        'en': 'sandbox-ai demo-device start: the emulated serial device this preset practises on (port 4000), on the host the board starts on',
        'de': 'sandbox-ai demo-device start: das emulierte serielle Gerät, an dem diese Vorlage übt (Port 4000), auf dem Host, auf dem das Board startet'},
    'Starting the emulated device on {host}…': {
        'en': 'Starting the emulated device on {host}…',
        'de': 'Das emulierte Gerät startet auf {host}…'},
    'Starting the emulated device…': {
        'en': 'Starting the emulated device…',
        'de': 'Das emulierte Gerät startet…'},
    'The emulated device runs on {host}: {said}': {
        'en': 'The emulated device runs on {host}: {said}',
        'de': 'Das emulierte Gerät läuft auf {host}: {said}'},
    'The emulated device did not start on {host}: {said}': {
        'en': 'The emulated device did not start on {host}: {said}',
        'de': 'Das emulierte Gerät ist auf {host} nicht gestartet: {said}'},
    'The emulated device runs: {said}': {
        'en': 'The emulated device runs: {said}',
        'de': 'Das emulierte Gerät läuft: {said}'},
    'The emulated device did not start: {said}': {
        'en': 'The emulated device did not start: {said}',
        'de': 'Das emulierte Gerät ist nicht gestartet: {said}'},
    'Repository': {
        'en': 'Repository',
        'de': 'Repository'},
    'Rule': {
        'en': 'Rule',
        'de': 'Regel'},
    'Severity': {
        'en': 'Severity',
        'de': 'Schweregrad'},
    'Line': {
        'en': 'Line',
        'de': 'Zeile'},
    "Starts on {host} (over SSH): workspace and mount paths are {host}'s - type them in, nothing of this computer is chosen. What its sandbox-ai does not know is greyed out and left out.": {
        'en': "Starts on {host} (over SSH): workspace and mount paths are {host}'s - type them in, nothing of this computer is chosen. What its sandbox-ai does not know is greyed out and left out.",
        'de': 'Startet auf {host} (über SSH): Pfade der Arbeitsordner und Mounts sind die von {host} - eintippen, nichts von diesem Rechner wird gewählt. Was dessen sandbox-ai nicht kennt, ist ausgegraut und wird weggelassen.'},
    "Keep what you gave {run} (allowed names and addresses, networks, DNS, ports, devices, workspaces) in its project's .sandbox-ai.json? Every later start of that project gets it.": {
        'en': "Keep what you gave {run} (allowed names and addresses, networks, DNS, ports, devices, workspaces) in its project's .sandbox-ai.json? Every later start of that project gets it.",
        'de': 'Behalten, was Sie {run} gegeben haben (erlaubte Namen und Adressen, Netze, DNS, Ports, Geräte, Arbeitsordner), in der .sandbox-ai.json seines Projekts? Jeder spätere Start dieses Projekts bekommt es.'},
    "It writes the project file on this machine; on {host} a project's file is written there (sandbox-ai wizard).": {
        'en': "It writes the project file on this machine; on {host} a project's file is written there (sandbox-ai wizard).",
        'de': 'Das schreibt die Projektdatei auf diesem Rechner; auf {host} wird die Datei eines Projekts dort geschrieben (sandbox-ai wizard).'},
    "Keep it for later starts (into the project's .sandbox-ai.json)": {
        'en': "Keep it for later starts (into the project's .sandbox-ai.json)",
        'de': 'Für spätere Starts behalten (in die .sandbox-ai.json des Projekts)'},
    'Keep for later starts…': {
        'en': 'Keep for later starts…',
        'de': 'Für spätere Starts behalten…'},
    "Keep it for later starts: the names and addresses you allowed (or approved always), wildcards, networks, DNS, host ports, devices and workspaces added go into the project's trusted .sandbox-ai.json; no Git logins (sandbox-ai net show --keep)": {
        'en': "Keep it for later starts: the names and addresses you allowed (or approved always), wildcards, networks, DNS, host ports, devices and workspaces added go into the project's trusted .sandbox-ai.json; no Git logins (sandbox-ai net show --keep)",
        'de': 'Für spätere Starts behalten: Die Namen und Adressen, die Sie erlaubt (oder immer freigegeben) haben, Wildcards, Netze, DNS, Host-Ports, hinzugefügte Geräte und Arbeitsordner kommen in die vertraute .sandbox-ai.json des Projekts; keine Git-Logins (sandbox-ai net show --keep)'},
    'Keep everything for later starts…': {
        'en': 'Keep everything for later starts…',
        'de': 'Alles für spätere Starts behalten…'},
    'Keep for later starts also what approvals opened once or for the run (sandbox-ai net show --keep-all)': {
        'en': 'Keep for later starts also what approvals opened once or for the run (sandbox-ai net show --keep-all)',
        'de': 'Für spätere Starts auch behalten, was Freigaben einmal oder für den Lauf geöffnet haben (sandbox-ai net show --keep-all)'},
    'Folders added at /workspaces/<name>, one per line (--workspace)': {
        'en': 'Folders added at /workspaces/<name>, one per line (--workspace)',
        'de': 'Ordner, hinzugefügt unter /workspaces/<name>, einer pro Zeile (--workspace)'},
    'Workspaces': {
        'en': 'Workspaces',
        'de': 'Arbeitsordner'},
    'In the sandbox at': {
        'en': 'In the sandbox at',
        'de': 'In der Sandbox unter'},
    'The agent may change it': {
        'en': 'The agent may change it',
        'de': 'Der Agent darf ihn ändern'},
    'Add a folder…': {
        'en': 'Add a folder…',
        'de': 'Ordner hinzufügen…'},
    'Remove this folder': {
        'en': 'Remove this folder',
        'de': 'Diesen Ordner entfernen'},
    'Folder {number}: which folder (choose it with …)': {
        'en': 'Folder {number}: which folder (choose it with …)',
        'de': 'Ordner {number}: Welcher Ordner? (Mit … auswählen)'},
    'Folder {number}: where the sandbox sees it (an absolute path such as /mnt/data)': {
        'en': 'Folder {number}: where the sandbox sees it (an absolute path such as /mnt/data)',
        'de': 'Ordner {number}: Wo sieht ihn die Sandbox? (Ein absoluter Pfad wie /mnt/data)'},
    'Folders the sandbox gets besides its workspaces (--mount), read-only unless the agent may change them; a folder of another machine is typed as sshfs://...': {
        'en': 'Folders the sandbox gets besides its workspaces (--mount), read-only unless the agent may change them; a folder of another machine is typed as sshfs://...',
        'de': 'Ordner, die die Sandbox neben ihren Arbeitsordnern bekommt (--mount), nur lesbar, außer der Agent darf sie ändern; ein Ordner eines anderen Rechners wird als sshfs://... eingegeben'},
    'Mounts': {
        'en': 'Mounts',
        'de': 'Mounts'},
    'names, separated by spaces (sandbox-ai mcp list)': {
        'en': 'names, separated by spaces (sandbox-ai mcp list)',
        'de': 'Namen, durch Leerzeichen getrennt (sandbox-ai mcp list)'},
    'Wait for it to end': {
        'en': 'Wait for it to end',
        'de': 'Auf sein Ende warten'},
    'How long Stop waits for a session or kept start to end (sandbox-ai stop --wait)': {
        'en': 'How long Stop waits for a session or kept start to end (sandbox-ai stop --wait)',
        'de': 'Wie lange Stoppen auf das Ende einer Sitzung oder eines aufbewahrten Starts wartet (sandbox-ai stop --wait)'},
    'Resume with…': {
        'en': 'Resume with…',
        'de': 'Fortsetzen mit…'},
    'Resume with': {
        'en': 'Resume with',
        'de': 'Fortsetzen mit'},
    'Start the selected kept start again with workspaces, mounts or MCP servers added (kept for its later starts), or restart it now (sandbox-ai resume)': {
        'en': 'Start the selected kept start again with workspaces, mounts or MCP servers added (kept for its later starts), or restart it now (sandbox-ai resume)',
        'de': 'Den gewählten aufbewahrten Start mit zusätzlichen Arbeitsordnern, Mounts oder MCP-Servern wieder starten (für seine späteren Starts behalten) oder ihn jetzt neu starten (sandbox-ai resume)'},
    'Keep for later starts: {run}': {
        'en': 'Keep for later starts: {run}',
        'de': 'Für spätere Starts behalten: {run}'},
    'On {host}: ': {
        'en': 'On {host}: ',
        'de': 'Auf {host}: '},
    '{agent} is waiting for you': {
        'en': '{agent} is waiting for you',
        'de': '{agent} wartet auf Sie'},
    'The terminal is waiting for you': {
        'en': 'The terminal is waiting for you',
        'de': 'Das Terminal wartet auf Sie'},
    "Podman (the image), Bubblewrap (the image's rootfs, checked and unpacked) or both": {
        'en': "Podman (the image), Bubblewrap (the image's rootfs, checked and unpacked) or both",
        'de': 'Podman (das Image), Bubblewrap (das Rootfs des Images, geprüft und entpackt) oder beides'},
    'a VPN profile (sandbox-ai vpn list); needs the full network': {
        'en': 'a VPN profile (sandbox-ai vpn list); needs the full network',
        'de': 'ein VPN-Profil (sandbox-ai vpn list); braucht das volle Netz'},
    'Do not pull the image (it is there already)': {
        'en': 'Do not pull the image (it is there already)',
        'de': 'Das Image nicht holen (es ist schon da)'},
    'Take it although its catalog is not signed by a trusted key (--unsigned)': {
        'en': 'Take it although its catalog is not signed by a trusted key (--unsigned)',
        'de': 'Übernehmen, obwohl sein Katalog nicht von einem vertrauten Schlüssel signiert ist (--unsigned)'},
    'a VPN profile in front (sandbox-ai vpn list)': {
        'en': 'a VPN profile in front (sandbox-ai vpn list)',
        'de': 'ein VPN-Profil davor (sandbox-ai vpn list)'},
    'no start: only the server': {
        'en': 'no start: only the server',
        'de': 'kein Start: nur der Server'},
    'For this agent start: started as it starts it (its backend and rules) and attached to it (--for)': {
        'en': 'For this agent start: started as it starts it (its backend and rules) and attached to it (--for)',
        'de': 'Für diesen Agenten-Start: so gestartet, wie er ihn startet (sein Backend und seine Regeln), und mit ihm verbunden (--for)'},
    'For the start': {
        'en': 'For the start',
        'de': 'Für den Start'},
    'Start the server sandbox: its backend, a VPN in front, or for an agent start (sandbox-ai mcp start)': {
        'en': 'Start the server sandbox: its backend, a VPN in front, or for an agent start (sandbox-ai mcp start)',
        'de': 'Die Server-Sandbox starten: ihr Backend, ein VPN davor oder für einen Agenten-Start (sandbox-ai mcp start)'},
    'another catalog instead: https://… or a file on the host (--catalog)': {
        'en': 'another catalog instead: https://… or a file on the host (--catalog)',
        'de': 'ein anderer Katalog stattdessen: https://… oder eine Datei auf dem Host (--catalog)'},
    'Catalog': {
        'en': 'Catalog',
        'de': 'Katalog'},
    'Add {name} on {host}': {
        'en': 'Add {name} on {host}',
        'de': '{name} auf {host} hinzufügen'},
    'Privacy check': {
        'en': 'Privacy check',
        'de': 'Datenschutzprüfung'},
    'Git repositories, one per line (absolute paths on the host chosen)': {
        'en': 'Git repositories, one per line (absolute paths on the host chosen)',
        'de': 'Git-Repositorys, eines pro Zeile (absolute Pfade auf dem gewählten Host)'},
    'Repositories': {
        'en': 'Repositories',
        'de': 'Repositorys'},
    "Your own rules (default: the project's --privacy-rules, else ~/.config/sandbox-ai/privacy if it exists)": {
        'en': "Your own rules (default: the project's --privacy-rules, else ~/.config/sandbox-ai/privacy if it exists)",
        'de': 'Ihre eigenen Regeln (Standard: --privacy-rules des Projekts, sonst ~/.config/sandbox-ai/privacy, falls vorhanden)'},
    'Rules folder': {
        'en': 'Rules folder',
        'de': 'Regelordner'},
    "the repository folder's name": {
        'en': "the repository folder's name",
        'de': 'der Name des Repository-Ordners'},
    'The name of the project rule file (--project)': {
        'en': 'The name of the project rule file (--project)',
        'de': 'Der Name der Projekt-Regeldatei (--project)'},
    'Every tracked and untracked file, also unchanged ones (--all)': {
        'en': 'Every tracked and untracked file, also unchanged ones (--all)',
        'de': 'Jede verfolgte und nicht verfolgte Datei, auch unveränderte (--all)'},
    'Details…': {
        'en': 'Details…',
        'de': 'Details…'},
    'Show where this sandbox-ai is installed, the keys its updates must be signed by and whether the policy demands it (sandbox-ai version --verbose)': {
        'en': 'Show where this sandbox-ai is installed, the keys its updates must be signed by and whether the policy demands it (sandbox-ai version --verbose)',
        'de': 'Zeigen, wo dieses sandbox-ai installiert ist, mit welchen Schlüsseln seine Updates signiert sein müssen und ob die Richtlinie das verlangt (sandbox-ai version --verbose)'},
    'Update to the newest signed release, or the version given, in a terminal (sandbox-ai update)': {
        'en': 'Update to the newest signed release, or the version given, in a terminal (sandbox-ai update)',
        'de': 'Auf das neueste signierte Release oder die angegebene Version aktualisieren, in einem Terminal (sandbox-ai update)'},
    'X.Y.Z (empty: the newest)': {
        'en': 'X.Y.Z (empty: the newest)',
        'de': 'X.Y.Z (leer: die neueste)'},
    'Update to this version (sandbox-ai update --version), e.g. to go back': {
        'en': 'Update to this version (sandbox-ai update --version), e.g. to go back',
        'de': 'Auf diese Version aktualisieren (sandbox-ai update --version), z. B. um zurückzugehen'},
    'Version to update to': {
        'en': 'Version to update to',
        'de': 'Version, auf die aktualisiert wird'},
    'Emulated device (sandbox-ai demo-device)': {
        'en': 'Emulated device (sandbox-ai demo-device)',
        'de': 'Emuliertes Gerät (sandbox-ai demo-device)'},
    'Privacy check on {host}: {path}': {
        'en': 'Privacy check on {host}: {path}',
        'de': 'Datenschutzprüfung auf {host}: {path}'},
    'Resolvers instead of the defaults (--nameserver; implies real DNS), separated by commas or spaces': {
        'en': 'Resolvers instead of the defaults (--nameserver; implies real DNS), separated by commas or spaces',
        'de': 'Resolver statt der Standard-Resolver (--nameserver; bedeutet echtes DNS), durch Kommas oder Leerzeichen getrennt'},
    "Also keep them for later starts: the options go into the project's .sandbox-ai.json, only while that file is exactly what you trusted (the new file is trusted at once); logins are kept as references, never as tokens (net allow --keep)": {
        'en': "Also keep them for later starts: the options go into the project's .sandbox-ai.json, only while that file is exactly what you trusted (the new file is trusted at once); logins are kept as references, never as tokens (net allow --keep)",
        'de': 'Auch für spätere Starts behalten: Die Optionen kommen in die .sandbox-ai.json des Projekts, nur solange diese Datei genau das ist, dem Sie vertraut haben (der neuen Datei wird sofort vertraut); Anmeldungen werden als Verweise behalten, nie als Tokens (net allow --keep)'},
    'Nameservers': {
        'en': 'Nameservers',
        'de': 'Nameserver'},
    'Later starts': {
        'en': 'Later starts',
        'de': 'Spätere Starts'},
    'Resume {name} with…': {
        'en': 'Resume {name} with…',
        'de': '{name} fortsetzen mit…'},
    'Resume {name} on {host} with…': {
        'en': 'Resume {name} on {host} with…',
        'de': '{name} auf {host} fortsetzen mit…'},
    'Only for kept starts (sessions).': {
        'en': 'Only for kept starts (sessions).',
        'de': 'Nur für aufbewahrte Starts (Sitzungen).'},
    'It is also kept for the later starts of its project: written into its trusted .sandbox-ai.json.': {
        'en': 'It is also kept for the later starts of its project: written into its trusted .sandbox-ai.json.',
        'de': 'Es bleibt auch für die späteren Starts seines Projekts: in dessen vertraute .sandbox-ai.json geschrieben.'},
    'Also what approvals opened once or for the run.': {
        'en': 'Also what approvals opened once or for the run.',
        'de': 'Auch, was Freigaben einmal oder für den Lauf geöffnet haben.'},
    'variables of the environment there, separated by spaces': {
        'en': 'variables of the environment there, separated by spaces',
        'de': 'Variablen der Umgebung dort, durch Leerzeichen getrennt'},
    'Variables': {
        'en': 'Variables',
        'de': 'Variablen'},
    'default (Podman when it is there)': {
        'en': 'default (Podman when it is there)',
        'de': 'Standard (Podman, wenn vorhanden)'},
    "Its catalog's signature does not verify: sandbox-ai refuses it anyway.": {
        'en': "Its catalog's signature does not verify: sandbox-ai refuses it anyway.",
        'de': 'Die Signatur seines Katalogs ist ungültig: sandbox-ai lehnt ihn trotzdem ab.'},
    'Start {name}': {
        'en': 'Start {name}',
        'de': '{name} starten'},
    'Start {name} on {host}': {
        'en': 'Start {name} on {host}',
        'de': '{name} auf {host} starten'},
    'as defined': {
        'en': 'as defined',
        'de': 'wie definiert'},
    'Start…': {
        'en': 'Start…',
        'de': 'Starten…'},
    "The MCP servers of {host} (sandbox-ai mcp there); paths are {host}'s.": {
        'en': "The MCP servers of {host} (sandbox-ai mcp there); paths are {host}'s.",
        'de': 'Die MCP-Server von {host} (sandbox-ai mcp dort); Pfade sind die von {host}.'},
    'Start the emulated serial device (on the port given)': {
        'en': 'Start the emulated serial device (on the port given)',
        'de': 'Das emulierte serielle Gerät starten (auf dem angegebenen Port)'},
    'Whether it runs, and where': {
        'en': 'Whether it runs, and where',
        'de': 'Ob es läuft, und wo'},
    'Stop the emulated device': {
        'en': 'Stop the emulated device',
        'de': 'Das emulierte Gerät stoppen'},
    'Emulated device: {action}': {
        'en': 'Emulated device: {action}',
        'de': 'Emuliertes Gerät: {action}'},
    '{host}: {said}': {
        'en': '{host}: {said}',
        'de': '{host}: {said}'},
    'The profile {name} starts on {host}, which is not a host of sandbox-ai hosts (any more): the host stays as chosen.': {
        'en': 'The profile {name} starts on {host}, which is not a host of sandbox-ai hosts (any more): the host stays as chosen.',
        'de': 'Das Profil {name} startet auf {host}, das (nicht mehr) zu den Hosts von sandbox-ai hosts gehört: Der Host bleibt wie gewählt.'},
    'Defined: {list}': {
        'en': 'Defined: {list}',
        'de': 'Definiert: {list}'},
    'Keep': {
        'en': 'Keep',
        'de': 'Behalten'},
    'Restart': {
        'en': 'Restart',
        'de': 'Neu starten'},
    'Start the selected running session again as it is: its sandbox, network, proxy, privacy check, MCP servers and services are set up anew; its state is kept and the agent continues its conversation (sandbox-ai resume NAME --restart)': {
        'en': 'Start the selected running session again as it is: its sandbox, network, proxy, privacy check, MCP servers and services are set up anew; its state is kept and the agent continues its conversation (sandbox-ai resume NAME --restart)',
        'de': 'Die gewählte laufende Sitzung so, wie sie ist, neu starten: Ihre Sandbox, ihr Netz, Proxy, Datenschutz-Prüfung, MCP-Server und Dienste werden neu eingerichtet; ihr Zustand bleibt, und der Agent setzt sein Gespräch fort (sandbox-ai resume NAME --restart)'},
    'It does not run: Resume starts it.': {
        'en': 'It does not run: Resume starts it.',
        'de': 'Sie läuft nicht: Fortsetzen startet sie.'},
    'Restart {name} now? Its sandbox starts again and everything in it is set up anew - network, proxy, privacy check, MCP servers, services; what runs in it ends. Its state is kept and the agent continues its conversation.': {
        'en': 'Restart {name} now? Its sandbox starts again and everything in it is set up anew - network, proxy, privacy check, MCP servers, services; what runs in it ends. Its state is kept and the agent continues its conversation.',
        'de': '{name} jetzt neu starten? Die Sandbox startet neu und alles darin wird neu eingerichtet - Netz, Proxy, Datenschutz-Prüfung, MCP-Server, Dienste; was darin läuft, endet. Ihr Zustand bleibt, und der Agent setzt sein Gespräch fort.'},
    'Its session does not run: Resume starts it again': {
        'en': 'Its session does not run: Resume starts it again',
        'de': 'Ihre Sitzung läuft nicht: Fortsetzen startet sie wieder'},
    'the SSH connection to its host broke (exit status 255)': {
        'en': 'the SSH connection to its host broke (exit status 255)',
        'de': 'die SSH-Verbindung zu ihrem Host ist abgerissen (Exit-Status 255)'},
    'the connection to it ended (exit status {status})': {
        'en': 'the connection to it ended (exit status {status})',
        'de': 'die Verbindung zu ihr endete (Exit-Status {status})'},
    '[sandbox-ai: {how}; {name} runs on: right-click the tab › Attach again]': {
        'en': '[sandbox-ai: {how}; {name} runs on: right-click the tab › Attach again]',
        'de': '[sandbox-ai: {how}; {name} läuft weiter: Rechtsklick auf den Tab › Erneut verbinden]'},
    'Reading the kits of that host…': {
        'en': 'Reading the kits of that host…',
        'de': 'Die Kits dieses Hosts werden gelesen…'},
    'The kits there could not be read ({error}): type the name or path.': {
        'en': 'The kits there could not be read ({error}): type the name or path.',
        'de': 'Die Kits dort konnten nicht gelesen werden ({error}): Namen oder Pfad eintippen.'},
    'Add unsigned': {
        'en': 'Add unsigned',
        'de': 'Unsigniert hinzufügen'},
    'nothing found ({count} files checked)': {
        'en': 'nothing found ({count} files checked)',
        'de': 'nichts gefunden ({count} Dateien geprüft)'},
    'A version is X.Y.Z, e.g. 0.1.76.': {
        'en': 'A version is X.Y.Z, e.g. 0.1.76.',
        'de': 'Eine Version ist X.Y.Z, z. B. 0.1.76.'},
    'The sandbox-ai on {host} does not know {option}': {
        'en': 'The sandbox-ai on {host} does not know {option}',
        'de': 'Das sandbox-ai auf {host} kennt {option} nicht'},
    'Restart {name} now? What runs in it ends; the agent continues its conversation.': {
        'en': 'Restart {name} now? What runs in it ends; the agent continues its conversation.',
        'de': '{name} jetzt neu starten? Was darin läuft, endet; der Agent setzt sein Gespräch fort.'},
    'Let {name} change these on its host, from now on at every start: {list}?': {
        'en': 'Let {name} change these on its host, from now on at every start: {list}?',
        'de': '{name} diese auf seinem Host ändern lassen, ab jetzt bei jedem Start: {list}?'},
    'Give {name} the tools of these MCP servers, from now on at every start: {list}?': {
        'en': 'Give {name} the tools of these MCP servers, from now on at every start: {list}?',
        'de': '{name} die Werkzeuge dieser MCP-Server geben, ab jetzt bei jedem Start: {list}?'},
    'Its catalog is not signed by a trusted key (sandbox/mcp-signers): sandbox-ai adds it only with --unsigned.': {
        'en': 'Its catalog is not signed by a trusted key (sandbox/mcp-signers): sandbox-ai adds it only with --unsigned.',
        'de': 'Sein Katalog ist nicht von einem vertrauten Schlüssel signiert (sandbox/mcp-signers): sandbox-ai fügt ihn nur mit --unsigned hinzu.'},
    "Its catalog's signature does not verify: sandbox-ai refuses it.": {
        'en': "Its catalog's signature does not verify: sandbox-ai refuses it.",
        'de': 'Die Signatur seines Katalogs ist ungültig: sandbox-ai lehnt ihn ab.'},
    'Start {name} for {start} and restart {start} now? What runs in it ends; the agent continues its conversation.': {
        'en': 'Start {name} for {start} and restart {start} now? What runs in it ends; the agent continues its conversation.',
        'de': '{name} für {start} starten und {start} jetzt neu starten? Was darin läuft, endet; der Agent setzt sein Gespräch fort.'},
    'Add {name} although its catalog is not signed by a trusted key? Nothing checked that the catalog is the one its publisher wrote.': {
        'en': 'Add {name} although its catalog is not signed by a trusted key? Nothing checked that the catalog is the one its publisher wrote.',
        'de': '{name} hinzufügen, obwohl sein Katalog nicht von einem vertrauten Schlüssel signiert ist? Nichts hat geprüft, dass der Katalog der ist, den sein Herausgeber geschrieben hat.'},
    'Let the MCP server {name} change these folders of its host: {list}?': {
        'en': 'Let the MCP server {name} change these folders of its host: {list}?',
        'de': 'Den MCP-Server {name} diese Ordner seines Hosts ändern lassen: {list}?'},
    'sandbox-ai version': {
        'en': 'sandbox-ai version',
        'de': 'sandbox-ai-Version'},
    # the wizard's Model step: a short radio button, the servers it means below it (wizard.py)
    'An LLM server of your own (its raw API)': {
        'en': 'An LLM server of your own (its raw API)',
        'de': 'Ein eigener LLM-Server (dessen rohe API)'},
    'LM Studio, Ollama, llama.cpp, vLLM or any OpenAI-compatible server, registered with sandbox-ai llm add.': {
        'en': 'LM Studio, Ollama, llama.cpp, vLLM or any OpenAI-compatible server, registered with sandbox-ai llm add.',
        'de': 'LM Studio, Ollama, llama.cpp, vLLM oder ein anderer OpenAI-kompatibler Server, eingetragen mit sandbox-ai llm add.'},
    # asked first (backend.NEEDS_CONFIRM): logins taken from an identity, a kit's hooks trusted (identities_page.py,
    # kits_page.py)
    'Remove these logins from the identity {name}: {list}? Their secrets stay in sandbox-ai secrets.': {
        'en': 'Remove these logins from the identity {name}: {list}? Their secrets stay in sandbox-ai secrets.',
        'de': 'Diese Anmeldungen aus der Identität {name} entfernen: {list}? Ihre Geheimnisse bleiben in sandbox-ai secrets.'},
    'Hooks of {name} you approve run in every later start with that kit. The terminal shows every hook and the full text of every file before you approve there.': {
        'en': 'Hooks of {name} you approve run in every later start with that kit. The terminal shows every hook and the full text of every file before you approve there.',
        'de': 'Hooks von {name}, die Sie freigeben, laufen bei jedem späteren Start mit diesem Kit. Das Terminal zeigt jeden Hook und den vollständigen Text jeder Datei, bevor Sie dort freigeben.'},
    'Open the review': {
        'en': 'Open the review',
        'de': 'Prüfung öffnen'},
    # presets and the Model choice beside the agent: Tor, the raw API, model servers (presets.py, ui.py, board_view.py,
    # wizard.py, wizard_llm.py)
    "The agent's own provider (cloud), or an LLM server of yours (sandbox-ai llm): --llm NAME[:MODEL], without --model": {
        'en': "The agent's own provider (cloud), or an LLM server of yours (sandbox-ai llm): --llm NAME[:MODEL], without --model",
        'de': 'Der eigene Anbieter des Agenten (Cloud) oder ein LLM-Server von Ihnen (sandbox-ai llm): --llm NAME[:MODELL], ohne --model'},
    'only this server': {
        'en': 'only this server',
        'de': 'nur dieser Server'},
    '--no-provider-defaults: the agent reaches the LLM server and nothing else': {
        'en': '--no-provider-defaults: the agent reaches the LLM server and nothing else',
        'de': '--no-provider-defaults: Der Agent erreicht den LLM-Server und sonst nichts'},
    "With an LLM server the model is the server's: choose NAME:MODEL as the LLM server": {
        'en': "With an LLM server the model is the server's: choose NAME:MODEL as the LLM server",
        'de': 'Mit einem LLM-Server ist das Modell das des Servers: Wählen Sie NAME:MODELL als LLM-Server'},
    'Local OpenAI-compatible API (raw)': {
        'en': 'Local OpenAI-compatible API (raw)',
        'de': 'Lokale OpenAI-kompatible API (roh)'},
    'Any server with the OpenAI API (a LiteLLM gateway, LocalAI, your own): only its address is opened, no cloud.': {
        'en': 'Any server with the OpenAI API (a LiteLLM gateway, LocalAI, your own): only its address is opened, no cloud.',
        'de': 'Jeder Server mit der OpenAI-API (ein LiteLLM-Gateway, LocalAI, Ihr eigener): Nur seine Adresse wird geöffnet, keine Cloud.'},
    'Everything through Tor': {
        'en': 'Everything through Tor',
        'de': 'Alles durch Tor'},
    "Every connection, the agent's own API connections included, leaves through Tor; lookups go to Tor's resolver and .onion names work. The allow-list and approvals apply as always.": {
        'en': "Every connection, the agent's own API connections included, leaves through Tor; lookups go to Tor's resolver and .onion names work. The allow-list and approvals apply as always.",
        'de': 'Jede Verbindung, auch die API-Verbindungen des Agenten, geht durch Tor hinaus; Namensauflösungen gehen an Tors Resolver, und .onion-Namen funktionieren. Freigabeliste und Rückfragen gelten wie immer.'},
    'OpenCode needs /v1/chat/completions, Codex /v1/responses. Claude Code speaks only the Anthropic Messages API: only with a server added with --anthropic.': {
        'en': 'OpenCode needs /v1/chat/completions, Codex /v1/responses. Claude Code speaks only the Anthropic Messages API: only with a server added with --anthropic.',
        'de': 'OpenCode braucht /v1/chat/completions, Codex /v1/responses. Claude Code spricht nur die Anthropic-Messages-API: nur mit einem Server, der mit --anthropic hinzugefügt wurde.'},
    'NAME:MODEL chooses a model (sandbox-ai llm models NAME lists them).': {
        'en': 'NAME:MODEL chooses a model (sandbox-ai llm models NAME lists them).',
        'de': 'NAME:MODELL wählt ein Modell (sandbox-ai llm models NAME listet sie).'},
    'Before the agent starts, tor must bootstrap and check.torproject.org must see a Tor exit; a failed check stops the start.': {
        'en': 'Before the agent starts, tor must bootstrap and check.torproject.org must see a Tor exit; a failed check stops the start.',
        'de': 'Bevor der Agent startet, muss tor sich verbinden und check.torproject.org einen Tor-Ausgang sehen; eine fehlgeschlagene Prüfung hält den Start an.'},
    "TCP over IPv4 only: no UDP (no QUIC, ping or NTP), no IPv6, slower; the agent's provider may refuse or challenge Tor exits.": {
        'en': "TCP over IPv4 only: no UDP (no QUIC, ping or NTP), no IPv6, slower; the agent's provider may refuse or challenge Tor exits.",
        'de': 'Nur TCP über IPv4: kein UDP (kein QUIC, Ping oder NTP), kein IPv6, langsamer; der Anbieter des Agenten kann Tor-Ausgänge ablehnen oder prüfen.'},
    '.onion names resolve and connect through Tor (with --dns every one the agent looks up).': {
        'en': '.onion names resolve and connect through Tor (with --dns every one the agent looks up).',
        'de': '.onion-Namen werden aufgelöst und durch Tor verbunden (mit --dns jeder, den der Agent nachschlägt).'},
    'OpenAI-compatible server': {
        'en': 'OpenAI-compatible server',
        'de': 'OpenAI-kompatibler Server'},
    'sandbox-ai llm add api --kind openai-compatible --url http://192.168.1.20:4000': {
        'en': 'sandbox-ai llm add api --kind openai-compatible --url http://192.168.1.20:4000',
        'de': 'sandbox-ai llm add api --kind openai-compatible --url http://192.168.1.20:4000'},
    'Tor profile': {
        'en': 'Tor profile',
        'de': 'Tor-Profil'},
    'sandbox-ai build tor; sandbox-ai vpn add anon --tor --socks': {
        'en': 'sandbox-ai build tor; sandbox-ai vpn add anon --tor --socks',
        'de': 'sandbox-ai build tor; sandbox-ai vpn add anon --tor --socks'},
    "The agent's own provider and login (no --llm)": {
        'en': "The agent's own provider and login (no --llm)",
        'de': 'Der eigene Anbieter und die Anmeldung des Agenten (kein --llm)'},
    "the agent's provider (cloud)": {
        'en': "the agent's provider (cloud)",
        'de': 'der Anbieter des Agenten (Cloud)'},
    # files: the two-pane file manager (files_page.py, files.py)
    'More than {count} files and folders; choose a smaller part.': {
        'en': 'More than {count} files and folders; choose a smaller part.',
        'de': 'Mehr als {count} Dateien und Ordner; wählen Sie einen kleineren Teil.'},
    'It belongs to UID {uid}: neither you nor one of your subordinate IDs (/etc/subuid), so no rootless Podman sandbox of yours made it.': {
        'en': 'It belongs to UID {uid}: neither you nor one of your subordinate IDs (/etc/subuid), so no rootless Podman sandbox of yours made it.',
        'de': 'Es gehört UID {uid}: weder Ihnen noch einer Ihrer untergeordneten IDs (/etc/subuid), also hat es keine Ihrer rootlosen Podman-Sandboxen angelegt.'},
    'The source was kept: {count} item(s) were not copied or changed while they were copied.': {
        'en': 'The source was kept: {count} item(s) were not copied or changed while they were copied.',
        'de': 'Die Quelle wurde behalten: {count} Einträge wurden nicht kopiert oder änderten sich während des Kopierens.'},
    'Cancelled after the copy: the source was kept.': {
        'en': 'Cancelled after the copy: the source was kept.',
        'de': 'Nach dem Kopieren abgebrochen: Die Quelle wurde behalten.'},
    'Kept in the source (added or changed after it was copied): {list}': {
        'en': 'Kept in the source (added or changed after it was copied): {list}',
        'de': 'In der Quelle behalten (nach dem Kopieren hinzugekommen oder geändert): {list}'},
    'Not a name for a file or folder: {name}': {
        'en': 'Not a name for a file or folder: {name}',
        'de': 'Kein Name für eine Datei oder einen Ordner: {name}'},
    'That name is too long.': {
        'en': 'That name is too long.',
        'de': 'Dieser Name ist zu lang.'},
    'A folder cannot be copied or moved into itself.': {
        'en': 'A folder cannot be copied or moved into itself.',
        'de': 'Ein Ordner kann nicht in sich selbst kopiert oder verschoben werden.'},
    '{name} is already there: the source and the target are the same folder.': {
        'en': '{name} is already there: the source and the target are the same folder.',
        'de': '{name} ist schon dort: Quelle und Ziel sind derselbe Ordner.'},
    '{name} was replaced meanwhile; nothing was changed.': {
        'en': '{name} was replaced meanwhile; nothing was changed.',
        'de': '{name} wurde inzwischen ersetzt; nichts wurde geändert.'},
    "Taking ownership works only below a sandbox's folder.": {
        'en': "Taking ownership works only below a sandbox's folder.",
        'de': 'Besitz übernehmen geht nur unterhalb des Ordners einer Sandbox.'},
    'Podman was not found: taking ownership needs rootless Podman (podman unshare).': {
        'en': 'Podman was not found: taking ownership needs rootless Podman (podman unshare).',
        'de': 'Podman wurde nicht gefunden: Besitz übernehmen braucht rootloses Podman (podman unshare).'},
    'podman unshare failed: {error}': {
        'en': 'podman unshare failed: {error}',
        'de': 'podman unshare ist fehlgeschlagen: {error}'},
    'Taking ownership failed: {error}': {
        'en': 'Taking ownership failed: {error}',
        'de': 'Besitz übernehmen ist fehlgeschlagen: {error}'},
    'Not a permission mode: {mode}': {
        'en': 'Not a permission mode: {mode}',
        'de': 'Kein Berechtigungsmodus: {mode}'},
    "Set-user-ID, set-group-ID and sticky bits are not set here (never below a sandbox's folder).": {
        'en': "Set-user-ID, set-group-ID and sticky bits are not set here (never below a sandbox's folder).",
        'de': 'Set-User-ID-, Set-Group-ID- und Sticky-Bits werden hier nicht gesetzt (nie unterhalb des Ordners einer Sandbox).'},
    'Files can only be given to you (UID {uid}).': {
        'en': 'Files can only be given to you (UID {uid}).',
        'de': 'Dateien können nur Ihnen gegeben werden (UID {uid}).'},
    'Group {gid} is not one of your groups.': {
        'en': 'Group {gid} is not one of your groups.',
        'de': 'Gruppe {gid} ist keine Ihrer Gruppen.'},
    'Folders nested more than {count} deep are not changed.': {
        'en': 'Folders nested more than {count} deep are not changed.',
        'de': 'Ordner, die tiefer als {count} Ebenen verschachtelt sind, werden nicht geändert.'},
    'removed while it was copied': {
        'en': 'removed while it was copied',
        'de': 'während des Kopierens entfernt'},
    '{count} steps still wait for a file system that does not answer (one that hangs?); nothing more is started until one of them has ended.': {
        'en': '{count} steps still wait for a file system that does not answer (one that hangs?); nothing more is started until one of them has ended.',
        'de': '{count} Schritte warten noch auf ein Dateisystem, das nicht antwortet (eines, das hängt?); nichts Weiteres wird begonnen, bis einer von ihnen geendet hat.'},
    '{path} was not listed: {count} listings of this pane still wait for a file system that does not answer (one that hangs?). Try again once one of them has come.': {
        'en': '{path} was not listed: {count} listings of this pane still wait for a file system that does not answer (one that hangs?). Try again once one of them has come.',
        'de': '{path} wurde nicht aufgelistet: {count} Auflistungen dieses Bereichs warten noch auf ein Dateisystem, das nicht antwortet (eines, das hängt?). Versuchen Sie es erneut, sobald eine von ihnen gekommen ist.'},
    'The change of the permissions before still waits for the file system (one that hangs?): Apply again once it has answered.': {
        'en': 'The change of the permissions before still waits for the file system (one that hangs?): Apply again once it has answered.',
        'de': 'Die Änderung der Berechtigungen davor wartet noch auf das Dateisystem (eines, das hängt?): Erneut „Übernehmen“, sobald es geantwortet hat.'},
    'The change of the permissions before took effect once the file system answered: {count} item(s) changed.': {
        'en': 'The change of the permissions before took effect once the file system answered: {count} item(s) changed.',
        'de': 'Die Änderung der Berechtigungen davor wurde wirksam, als das Dateisystem antwortete: {count} Einträge geändert.'},
    'the copy itself': {
        'en': 'the copy itself',
        'de': 'die Kopie selbst'},
    'Owner': {
        'en': 'Owner',
        'de': 'Besitzer'},
    "{uid} (a sandbox's)": {
        'en': "{uid} (a sandbox's)",
        'de': '{uid} (einer Sandbox)'},
    'Deleting {count} item(s)…': {
        'en': 'Deleting {count} item(s)…',
        'de': '{count} Einträge werden gelöscht…'},
    'Changing the owner of {count} item(s)…': {
        'en': 'Changing the owner of {count} item(s)…',
        'de': 'Besitzer von {count} Einträgen wird geändert…'},
    'Taking ownership of {count} item(s)…': {
        'en': 'Taking ownership of {count} item(s)…',
        'de': 'Besitz von {count} Einträgen wird übernommen…'},
    'Owner and group': {
        'en': 'Owner and group',
        'de': 'Besitzer und Gruppe'},
    'unchanged': {
        'en': 'unchanged',
        'de': 'unverändert'},
    'Also everything in the folders': {
        'en': 'Also everything in the folders',
        'de': 'Auch alles in den Ordnern'},
    'Group': {
        'en': 'Group',
        'de': 'Gruppe'},
    'Without it, names that exist in the target are left alone; with it, you are asked before they are replaced': {
        'en': 'Without it, names that exist in the target are left alone; with it, you are asked before they are replaced',
        'de': 'Ohne dies bleiben Namen, die im Ziel schon existieren, unangetastet; damit werden Sie gefragt, bevor sie ersetzt werden'},
    '{text} {count} file(s) and folder(s), {size}': {
        'en': '{text} {count} file(s) and folder(s), {size}',
        'de': '{text} {count} Dateien und Ordner, {size}'},
    'Moving {count} item(s) to {target}…': {
        'en': 'Moving {count} item(s) to {target}…',
        'de': '{count} Einträge werden nach {target} verschoben…'},
    'Copying {count} item(s) to {target}…': {
        'en': 'Copying {count} item(s) to {target}…',
        'de': '{count} Einträge werden nach {target} kopiert…'},
    'Replace existing files?': {
        'en': 'Replace existing files?',
        'de': 'Vorhandene Dateien ersetzen?'},
    'Already in {target}: {count} of {total} (from {source}). Replace them? Files are replaced, folders are filled with what is copied.': {
        'en': 'Already in {target}: {count} of {total} (from {source}). Replace them? Files are replaced, folders are filled with what is copied.',
        'de': 'Schon in {target}: {count} von {total} (aus {source}). Ersetzen? Dateien werden ersetzt, Ordner mit dem Kopierten gefüllt.'},
    'Rename': {
        'en': 'Rename',
        'de': 'Umbenennen'},
    'New name for {name}:': {
        'en': 'New name for {name}:',
        'de': 'Neuer Name für {name}:'},
    '{name} renamed to {new}.': {
        'en': '{name} renamed to {new}.',
        'de': '{name} in {new} umbenannt.'},
    'New folder': {
        'en': 'New folder',
        'de': 'Neuer Ordner'},
    'Name of the new folder in {folder}:': {
        'en': 'Name of the new folder in {folder}:',
        'de': 'Name des neuen Ordners in {folder}:'},
    'Folder {name} created.': {
        'en': 'Folder {name} created.',
        'de': 'Ordner {name} angelegt.'},
    'Permissions': {
        'en': 'Permissions',
        'de': 'Berechtigungen'},
    'Mode (octal, e.g. 644 or 755) for {count} item(s):': {
        'en': 'Mode (octal, e.g. 644 or 755) for {count} item(s):',
        'de': 'Modus (oktal, z. B. 644 oder 755) für {count} Einträge:'},
    '{count} file(s) and folder(s) changed.': {
        'en': '{count} file(s) and folder(s) changed.',
        'de': '{count} Dateien und Ordner geändert.'},
    'The folder above (Backspace)': {
        'en': 'The folder above (Backspace)',
        'de': 'Der Ordner darüber (Rücktaste)'},
    'List the folder again ({shortcut})': {
        'en': 'List the folder again ({shortcut})',
        'de': 'Den Ordner neu auflisten ({shortcut})'},
    # == file manager: hosts in either pane (0.1.98) ==
    'Files on:': {
        'en': 'Files on:',
        'de': 'Dateien auf:'},
    'Where this pane lists': {
        'en': 'Where this pane lists',
        'de': 'Wo dieser Bereich auflistet'},
    'Files of the right pane': {
        'en': 'Files of the right pane',
        'de': 'Dateien des rechten Bereichs'},
    'Browse a remote system over SSH and SFTP in this pane (keys and your ssh-agent only)': {
        'en': 'Browse a remote system over SSH and SFTP in this pane (keys and your ssh-agent only)',
        'de': 'Ein entferntes System über SSH und SFTP in diesem Bereich durchsuchen (nur Schlüssel und Ihr ssh-agent)'},
    "This machine's files, from your HOME folder": {
        'en': "This machine's files, from your HOME folder",
        'de': 'Die Dateien dieses Rechners, ab Ihrem HOME-Ordner'},
    'Host {name} ({target})': {
        'en': 'Host {name} ({target})',
        'de': 'Host {name} ({target})'},
    'Host {name}': {
        'en': 'Host {name}',
        'de': 'Host {name}'},
    "A host of sandbox-ai's where sandboxes run: its files over SSH and SFTP, from its HOME; they count as an agent's": {
        'en': "A host of sandbox-ai's where sandboxes run: its files over SSH and SFTP, from its HOME; they count as an agent's",
        'de': 'Ein Host von sandbox-ai, auf dem Sandboxen laufen: seine Dateien über SSH und SFTP, ab seinem HOME; sie gelten als Dateien eines Agenten'},
    "{name} has no SSH address among sandbox-ai's hosts (sandbox-ai hosts).": {
        'en': "{name} has no SSH address among sandbox-ai's hosts (sandbox-ai hosts).",
        'de': '{name} hat keine SSH-Adresse unter den Hosts von sandbox-ai (sandbox-ai hosts).'},
    'Free space: not known (the SFTP server does not tell)': {
        'en': 'Free space: not known (the SFTP server does not tell)',
        'de': 'Freier Platz: unbekannt (der SFTP-Server nennt ihn nicht)'},
    'Copy to {host}?': {
        'en': 'Copy to {host}?',
        'de': 'Nach {host} kopieren?'},
    'Move to {host}?': {
        'en': 'Move to {host}?',
        'de': 'Nach {host} verschieben?'},
    'Move to {host}': {
        'en': 'Move to {host}',
        'de': 'Nach {host} verschieben'},
    "{count} item(s) from {source} would go into {folder} on {host}, a host of sandbox-ai's where sandboxes run and agents may read them. Go ahead?": {
        'en': "{count} item(s) from {source} would go into {folder} on {host}, a host of sandbox-ai's where sandboxes run and agents may read them. Go ahead?",
        'de': '{count} Einträge aus {source} kämen nach {folder} auf {host}, einen Host von sandbox-ai, auf dem Sandboxen laufen und Agenten sie lesen können. Fortfahren?'},
    'Copying {count} item(s) to {target} through this machine…': {
        'en': 'Copying {count} item(s) to {target} through this machine…',
        'de': '{count} Einträge werden über diesen Rechner nach {target} kopiert…'},
    'Moving {count} item(s) to {target} through this machine…': {
        'en': 'Moving {count} item(s) to {target} through this machine…',
        'de': '{count} Einträge werden über diesen Rechner nach {target} verschoben…'},
    'Show in this pane': {
        'en': 'Show in this pane',
        'de': 'In diesem Bereich zeigen'},
    'Owner and group of {count} item(s):': {
        'en': 'Owner and group of {count} item(s):',
        'de': 'Besitzer und Gruppe von {count} Einträgen:'},
    'Copy (F5)': {
        'en': 'Copy (F5)',
        'de': 'Kopieren (F5)'},
    "Copy the selected items into the other pane's folder": {
        'en': "Copy the selected items into the other pane's folder",
        'de': 'Die gewählten Einträge in den Ordner der anderen Seite kopieren'},
    'Move (F6)': {
        'en': 'Move (F6)',
        'de': 'Verschieben (F6)'},
    "Move the selected items into the other pane's folder: copied, the source removed only when the copy is complete": {
        'en': "Move the selected items into the other pane's folder: copied, the source removed only when the copy is complete",
        'de': 'Die gewählten Einträge in den Ordner der anderen Seite verschieben: kopiert, die Quelle erst entfernt, wenn die Kopie vollständig ist'},
    'New folder (F7)': {
        'en': 'New folder (F7)',
        'de': 'Neuer Ordner (F7)'},
    'Create a new folder in the active pane': {
        'en': 'Create a new folder in the active pane',
        'de': 'Einen neuen Ordner im aktiven Bereich anlegen'},
    'Delete (F8)': {
        'en': 'Delete (F8)',
        'de': 'Löschen (F8)'},
    'Delete the selected items (asks first)': {
        'en': 'Delete the selected items (asks first)',
        'de': 'Die gewählten Einträge löschen (fragt vorher)'},
    'Rename (F2)': {
        'en': 'Rename (F2)',
        'de': 'Umbenennen (F2)'},
    'Rename the selected item': {
        'en': 'Rename the selected item',
        'de': 'Den gewählten Eintrag umbenennen'},
    'Permissions…': {
        'en': 'Permissions…',
        'de': 'Berechtigungen…'},
    "Change the permission bits (never set-ID or sticky bits in a sandbox's folder)": {
        'en': "Change the permission bits (never set-ID or sticky bits in a sandbox's folder)",
        'de': 'Die Berechtigungsbits ändern (nie Set-ID- oder Sticky-Bits im Ordner einer Sandbox)'},
    'Owner…': {
        'en': 'Owner…',
        'de': 'Besitzer…'},
    'Give the selected items to you or one of your groups': {
        'en': 'Give the selected items to you or one of your groups',
        'de': 'Die gewählten Einträge Ihnen oder einer Ihrer Gruppen geben'},
    'Take ownership…': {
        'en': 'Take ownership…',
        'de': 'Besitz übernehmen…'},
    'Take back what a rootless Podman sandbox wrote as another user (podman unshare chown)': {
        'en': 'Take back what a rootless Podman sandbox wrote as another user (podman unshare chown)',
        'de': 'Zurücknehmen, was eine rootlose Podman-Sandbox als anderer Benutzer schrieb (podman unshare chown)'},
    'Choose a folder in both panes first.': {
        'en': 'Choose a folder in both panes first.',
        'de': 'Wählen Sie zuerst auf beiden Seiten einen Ordner.'},
    'Choose a folder first.': {
        'en': 'Choose a folder first.',
        'de': 'Wählen Sie zuerst einen Ordner.'},
    'Delete?': {
        'en': 'Delete?',
        'de': 'Löschen?'},
    'Delete this folder with everything in it?\n\n{path}\n\nThis cannot be undone.': {
        'en': 'Delete this folder with everything in it?\n\n{path}\n\nThis cannot be undone.',
        'de': 'Diesen Ordner mit allem darin löschen?\n\n{path}\n\nDas lässt sich nicht rückgängig machen.'},
    'Delete this link? It is removed, not what it points to.\n\n{path}\n\nThis cannot be undone.': {
        'en': 'Delete this link? It is removed, not what it points to.\n\n{path}\n\nThis cannot be undone.',
        'de': 'Diesen Link löschen? Er wird entfernt, nicht sein Ziel.\n\n{path}\n\nDas lässt sich nicht rückgängig machen.'},
    'Delete this file?\n\n{path}\n\nThis cannot be undone.': {
        'en': 'Delete this file?\n\n{path}\n\nThis cannot be undone.',
        'de': 'Diese Datei löschen?\n\n{path}\n\nDas lässt sich nicht rückgängig machen.'},
    '… and {count} more (all of them under Details)': {
        'en': '… and {count} more (all of them under Details)',
        'de': '… und {count} weitere (alle unter Details)'},
    'Delete these {count} items? Folders are deleted with everything in them; links are removed, not what they point to.\n\n{paths}\n\nThis cannot be undone.': {
        'en': 'Delete these {count} items? Folders are deleted with everything in them; links are removed, not what they point to.\n\n{paths}\n\nThis cannot be undone.',
        'de': 'Diese {count} Einträge löschen? Ordner werden mit allem darin gelöscht; Links werden entfernt, nicht ihr Ziel.\n\n{paths}\n\nDas lässt sich nicht rückgängig machen.'},
    '{count} file(s) and folder(s) deleted.': {
        'en': '{count} file(s) and folder(s) deleted.',
        'de': '{count} Dateien und Ordner gelöscht.'},
    'Permissions of {count} item(s) changed.': {
        'en': 'Permissions of {count} item(s) changed.',
        'de': 'Berechtigungen von {count} Einträgen geändert.'},
    'not changed: {list}': {
        'en': 'not changed: {list}',
        'de': 'nicht geändert: {list}'},
    'Take ownership': {
        'en': 'Take ownership',
        'de': 'Besitz übernehmen'},
    'Make you the owner of {count} item(s) in {folder} and of everything in them? What the sandbox wrote as another user (one of your subordinate UIDs) becomes yours again (podman unshare chown); links are changed themselves, never followed.': {
        'en': 'Make you the owner of {count} item(s) in {folder} and of everything in them? What the sandbox wrote as another user (one of your subordinate UIDs) becomes yours again (podman unshare chown); links are changed themselves, never followed.',
        'de': 'Sie zum Besitzer von {count} Einträgen in {folder} und von allem darin machen? Was die Sandbox als anderer Benutzer (eine Ihrer untergeordneten UIDs) schrieb, gehört wieder Ihnen (podman unshare chown); Links werden selbst geändert, nie verfolgt.'},
    'Look for sandboxes and sessions again': {
        'en': 'Look for sandboxes and sessions again',
        'de': 'Erneut nach Sandboxen und Sitzungen suchen'},
    "Browse another folder as an agent's": {
        'en': "Browse another folder as an agent's",
        'de': 'Einen anderen Ordner wie einen des Agenten durchsuchen'},
    'Home': {
        'en': 'Home',
        'de': 'Persönlicher Ordner'},
    'HOME of what the pane shows - this machine or a remote system -, or the top of a sandbox\'s folder (Alt+Home)': {
        'en': 'HOME of what the pane shows - this machine or a remote system -, or the top of a sandbox\'s folder (Alt+Home)',
        'de': 'HOME dessen, was der Bereich zeigt - dieser Rechner oder ein entferntes System -, oder der oberste Ordner einer Sandbox (Alt+Pos1)'},
    "This folder belongs to a sandbox: what is copied from here is treated like the agent's files (never executable, links not followed).": {
        'en': "This folder belongs to a sandbox: what is copied from here is treated like the agent's files (never executable, links not followed).",
        'de': 'Dieser Ordner gehört einer Sandbox: Was von hier kopiert wird, wird wie Dateien des Agenten behandelt (nie ausführbar, Links nicht verfolgt).'},
    '{size} moved (files: {files}, folders: {folders})': {
        'en': '{size} moved (files: {files}, folders: {folders})',
        'de': '{size} verschoben (Dateien: {files}, Ordner: {folders})'},
    'What a rootless Podman sandbox wrote as another user can be taken back with “Take ownership”.': {
        'en': 'What a rootless Podman sandbox wrote as another user can be taken back with “Take ownership”.',
        'de': 'Was eine rootlose Podman-Sandbox als anderer Benutzer schrieb, lässt sich mit „Besitz übernehmen“ zurücknehmen.'},
    "{path} goes through a symbolic link in a sandbox's folder; it is not followed.": {
        'en': "{path} goes through a symbolic link in a sandbox's folder; it is not followed.",
        'de': '{path} führt über einen symbolischen Link im Ordner einer Sandbox; er wird nicht verfolgt.'},
    # sandboxes: the tree of hosts, starts and what belongs to each start (start_tree.py)
    'Helper': {
        'en': 'Helper',
        'de': 'Helfer'},
    'Pod': {
        'en': 'Pod',
        'de': 'Pod'},
    'Companion': {
        'en': 'Companion',
        'de': 'Begleiter'},
    'Team': {
        'en': 'Team',
        'de': 'Team'},
    'no answer, last seen {ago}': {
        'en': 'no answer, last seen {ago}',
        'de': 'keine Antwort, zuletzt gesehen {ago}'},
    'no answer, not seen yet': {
        'en': 'no answer, not seen yet',
        'de': 'keine Antwort, noch nie gesehen'},
    'answers, seen {ago}': {
        'en': 'answers, seen {ago}',
        'de': 'antwortet, gesehen {ago}'},
    'not read yet': {
        'en': 'not read yet',
        'de': 'noch nicht gelesen'},
    'Its starts, read over SSH (sandbox-ai hosts)': {
        'en': 'Its starts, read over SSH (sandbox-ai hosts)',
        'de': 'Seine Starts, über SSH gelesen (sandbox-ai hosts)'},
    'Starts: {count}, running: {running}': {
        'en': 'Starts: {count}, running: {running}',
        'de': 'Starts: {count}, laufend: {running}'},
    'not running': {
        'en': 'not running',
        'de': 'läuft nicht'},
    'It reaches this MCP server while it runs.': {
        'en': 'It reaches this MCP server while it runs.',
        'de': 'Er erreicht diesen MCP-Server, solange er läuft.'},
    'It reaches this MCP server at its next start (its --mcp).': {
        'en': 'It reaches this MCP server at its next start (its --mcp).',
        'de': 'Er erreicht diesen MCP-Server bei seinem nächsten Start (sein --mcp).'},
    'A helper: another agent in a sandbox of its own, which it asks (--helper).': {
        'en': 'A helper: another agent in a sandbox of its own, which it asks (--helper).',
        'de': 'Ein Helfer: ein anderer Agent in einer eigenen Sandbox, den er fragt (--helper).'},
    'This MCP server serves {name}: it reaches it while it runs or at its next start.': {
        'en': 'This MCP server serves {name}: it reaches it while it runs or at its next start.',
        'de': 'Dieser MCP-Server bedient {name}: der erreicht ihn, solange er läuft, oder bei seinem nächsten Start.'},
    'Its Podman pod: Pause and Resume freeze and thaw it.': {
        'en': 'Its Podman pod: Pause and Resume freeze and thaw it.',
        'de': 'Sein Podman-Pod: Pausieren und Fortsetzen frieren ihn ein und tauen ihn auf.'},
    'Another agent in the same sandbox (--with).': {
        'en': 'Another agent in the same sandbox (--with).',
        'de': 'Ein weiterer Agent in derselben Sandbox (--with).'},
    'The team it works in (sandbox-ai team).': {
        'en': 'The team it works in (sandbox-ai team).',
        'de': 'Das Team, in dem er arbeitet (sandbox-ai team).'},
    'Double-click goes to its own row, whose buttons act on it.': {
        'en': 'Double-click goes to its own row, whose buttons act on it.',
        'de': 'Ein Doppelklick führt zu seiner eigenen Zeile, deren Schaltflächen auf ihn wirken.'},
    "A host's row: select one of its starts below it.": {
        'en': "A host's row: select one of its starts below it.",
        'de': 'Die Zeile eines Hosts: einen seiner Starts darunter auswählen.'},
    'What belongs to the start above it: select the start itself to act on it.': {
        'en': 'What belongs to the start above it: select the start itself to act on it.',
        'de': 'Gehört zum Start darüber: den Start selbst auswählen, um auf ihn zu wirken.'},
    # the wizard's Model step and own model servers (wizard.py, wizard_llm.py, preset_gallery.py)
    'Add an LLM server': {
        'en': 'Add an LLM server',
        'de': 'Einen LLM-Server hinzufügen'},
    "The model is the server's: --llm NAME:MODEL (the launcher refuses --model with --llm)": {
        'en': "The model is the server's: --llm NAME:MODEL (the launcher refuses --model with --llm)",
        'de': 'Das Modell ist das des Servers: --llm NAME:MODELL (der Launcher lehnt --model zusammen mit --llm ab)'},
    "Where the model runs: the agent's provider in the cloud, or an LLM server of your own (its raw API).": {
        'en': "Where the model runs: the agent's provider in the cloud, or an LLM server of your own (its raw API).",
        'de': 'Wo das Modell läuft: beim Anbieter des Agenten in der Cloud oder auf einem eigenen LLM-Server (dessen rohe API).'},
    "The agent's provider (cloud)": {
        'en': "The agent's provider (cloud)",
        'de': 'Der Anbieter des Agenten (Cloud)'},
    'Where the model runs': {
        'en': 'Where the model runs',
        'de': 'Wo das Modell läuft'},
    'Add a server…': {
        'en': 'Add a server…',
        'de': 'Server hinzufügen…'},
    'Register an LLM server of your own (sandbox-ai llm add), then check it for the agent (sandbox-ai llm check)': {
        'en': 'Register an LLM server of your own (sandbox-ai llm add), then check it for the agent (sandbox-ai llm check)',
        'de': 'Einen eigenen LLM-Server eintragen (sandbox-ai llm add) und dann für den Agenten prüfen (sandbox-ai llm check)'},
    'Read the registered servers again (sandbox-ai llm list)': {
        'en': 'Read the registered servers again (sandbox-ai llm list)',
        'de': 'Die eingetragenen Server neu lesen (sandbox-ai llm list)'},
    'List its models': {
        'en': 'List its models',
        'de': 'Seine Modelle auflisten'},
    'Ask the server for the models it offers now (sandbox-ai llm models)': {
        'en': 'Ask the server for the models it offers now (sandbox-ai llm models)',
        'de': 'Den Server nach den Modellen fragen, die er jetzt anbietet (sandbox-ai llm models)'},
    'Servers': {
        'en': 'Servers',
        'de': 'Server'},
    'choose one the server lists, or type its name': {
        'en': 'choose one the server lists, or type its name',
        'de': 'eines wählen, das der Server auflistet, oder seinen Namen eingeben'},
    'Its model': {
        'en': 'Its model',
        'de': 'Sein Modell'},
    'only this server (no cloud: --no-provider-defaults)': {
        'en': 'only this server (no cloud: --no-provider-defaults)',
        'de': 'nur dieser Server (keine Cloud: --no-provider-defaults)'},
    'The agent reaches this server and what you allow on the next pages, not its cloud provider': {
        'en': 'The agent reaches this server and what you allow on the next pages, not its cloud provider',
        'de': 'Der Agent erreicht diesen Server und was Sie auf den nächsten Seiten erlauben, nicht seinen Cloud-Anbieter'},
    'Reading the LLM servers (sandbox-ai llm list)…': {
        'en': 'Reading the LLM servers (sandbox-ai llm list)…',
        'de': 'Die LLM-Server werden gelesen (sandbox-ai llm list)…'},
    'Asking {name} for its models (sandbox-ai llm models)…': {
        'en': 'Asking {name} for its models (sandbox-ai llm models)…',
        'de': '{name} wird nach seinen Modellen gefragt (sandbox-ai llm models)…'},
    'How starts name it: --llm NAME[:MODEL]': {
        'en': 'How starts name it: --llm NAME[:MODEL]',
        'de': 'Wie Starts ihn nennen: --llm NAME[:MODELL]'},
    'VPN profile (optional)': {
        'en': 'VPN profile (optional)',
        'de': 'VPN-Profil (optional)'},
    'Add and check': {
        'en': 'Add and check',
        'de': 'Hinzufügen und prüfen'},
    'The LLM servers could not be read: {error}': {
        'en': 'The LLM servers could not be read: {error}',
        'de': 'Die LLM-Server konnten nicht gelesen werden: {error}'},
    "{name} did not list its models: {error}. Type the model's name, or check that the server runs.": {
        'en': "{name} did not list its models: {error}. Type the model's name, or check that the server runs.",
        'de': '{name} hat seine Modelle nicht aufgelistet: {error}. Geben Sie den Namen des Modells ein oder prüfen Sie, ob der Server läuft.'},
    '{name} offers {count} models.': {
        'en': '{name} offers {count} models.',
        'de': '{name} bietet {count} Modelle an.'},
    '{name} offers no model now: load one on the server, or type its name.': {
        'en': '{name} offers no model now: load one on the server, or type its name.',
        'de': '{name} bietet gerade kein Modell an: Laden Sie eines auf dem Server oder geben Sie seinen Namen ein.'},
    '{agent} can use {name}.': {
        'en': '{agent} can use {name}.',
        'de': '{agent} kann {name} nutzen.'},
    "{name} is on this machine's loopback: only the Podman backend reaches it, not Bubblewrap.": {
        'en': "{name} is on this machine's loopback: only the Podman backend reaches it, not Bubblewrap.",
        'de': '{name} liegt auf dem Loopback dieses Rechners: nur das Podman-Backend erreicht ihn, nicht Bubblewrap.'},
    'Choose an LLM server, or add one (Add a server…).': {
        'en': 'Choose an LLM server, or add one (Add a server…).',
        'de': 'Wählen Sie einen LLM-Server oder fügen Sie einen hinzu (Server hinzufügen…).'},
    "Most local servers need no key. A key typed here is kept as a secret of sandbox-ai (standard input, never a command line); the server's entry only names that secret, and the proxy adds the key on the wire.": {
        'en': "Most local servers need no key. A key typed here is kept as a secret of sandbox-ai (standard input, never a command line); the server's entry only names that secret, and the proxy adds the key on the wire.",
        'de': 'Die meisten lokalen Server brauchen keinen Schlüssel. Ein hier eingegebener Schlüssel wird als Geheimnis von sandbox-ai abgelegt (Standardeingabe, nie eine Befehlszeile); der Eintrag des Servers nennt nur dieses Geheimnis, und der Proxy fügt den Schlüssel unterwegs hinzu.'},
    'sandbox-ai llm add refused {name}: {error}': {
        'en': 'sandbox-ai llm add refused {name}: {error}',
        'de': 'sandbox-ai llm add hat {name} abgelehnt: {error}'},
    'Check of {name}': {
        'en': 'Check of {name}',
        'de': 'Prüfung von {name}'},
    "the server's default ({model})": {
        'en': "the server's default ({model})",
        'de': 'die Vorgabe des Servers ({model})'},
    '{name} added and checked for {agent}.': {
        'en': '{name} added and checked for {agent}.',
        'de': '{name} hinzugefügt und für {agent} geprüft.'},
    'A server named {name} is registered already: choose another name.': {
        'en': 'A server named {name} is registered already: choose another name.',
        'de': 'Ein Server namens {name} ist schon eingetragen: Wählen Sie einen anderen Namen.'},
    'No LLM server yet: “Add a server…” registers one (sandbox-ai llm add).': {
        'en': 'No LLM server yet: “Add a server…” registers one (sandbox-ai llm add).',
        'de': 'Noch kein LLM-Server: „Server hinzufügen…“ trägt einen ein (sandbox-ai llm add).'},
    'loaded': {
        'en': 'loaded',
        'de': 'geladen'},
    '{name} was added, but the check for {agent} found problems (does the server run, and at this URL?):': {
        'en': '{name} was added, but the check for {agent} found problems (does the server run, and at this URL?):',
        'de': '{name} wurde hinzugefügt, aber die Prüfung für {agent} fand Probleme (läuft der Server, und unter dieser URL?):'},
    '{agent} cannot use this server.': {
        'en': '{agent} cannot use this server.',
        'de': '{agent} kann diesen Server nicht nutzen.'},
    'llama.cpp': {
        'en': 'llama.cpp',
        'de': 'llama.cpp'},
    'OpenAI-compatible API': {
        'en': 'OpenAI-compatible API',
        'de': 'OpenAI-kompatible API'},
    'Claude Code needs a server with the Anthropic Messages API (Ollama, LM Studio, llama.cpp, vLLM, or an OpenAI-compatible one added with --anthropic); Codex and OpenCode can use this one.': {
        'en': 'Claude Code needs a server with the Anthropic Messages API (Ollama, LM Studio, llama.cpp, vLLM, or an OpenAI-compatible one added with --anthropic); Codex and OpenCode can use this one.',
        'de': 'Claude Code braucht einen Server mit der Anthropic Messages API (Ollama, LM Studio, llama.cpp, vLLM oder einen OpenAI-kompatiblen, mit --anthropic hinzugefügt); Codex und OpenCode können diesen nutzen.'},
    'Choose or type a model: {name} has no default model, so a start needs one.': {
        'en': 'Choose or type a model: {name} has no default model, so a start needs one.',
        'de': 'Wählen Sie ein Modell oder geben Sie eines ein: {name} hat kein voreingestelltes Modell, also braucht ein Start eines.'},
    "Not a server's name: {name}": {
        'en': "Not a server's name: {name}",
        'de': 'Kein Name eines Servers: {name}'},
    'not a list of servers': {
        'en': 'not a list of servers',
        'de': 'keine Liste von Servern'},
    'not a list of models': {
        'en': 'not a list of models',
        'de': 'keine Liste von Modellen'},
    'Agents: {agents}': {
        'en': 'Agents: {agents}',
        'de': 'Agenten: {agents}'},
    # sandboxes: the other hosts' starts beside this account's own
    'A command runs.': {
        'en': 'A command runs.',
        'de': 'Ein Befehl läuft.'},
    'Not a question of sandbox-ai: {ident}': {
        'en': 'Not a question of sandbox-ai: {ident}',
        'de': 'Keine Frage von sandbox-ai: {ident}'},
    "Not a start's name: {ident}": {
        'en': "Not a start's name: {ident}",
        'de': 'Kein Name eines Starts: {ident}'},
    'this machine': {
        'en': 'this machine',
        'de': 'dieser Rechner'},
    '{count} on other hosts': {
        'en': '{count} on other hosts',
        'de': '{count} auf anderen Hosts'},
    'Not while its state on {host} is {state}.': {
        'en': 'Not while its state on {host} is {state}.',
        'de': 'Nicht, solange sein Zustand auf {host} {state} ist.'},
    'End the selected start on {host} (sandbox-ai stop there)': {
        'en': 'End the selected start on {host} (sandbox-ai stop there)',
        'de': 'Den gewählten Start auf {host} beenden (dort sandbox-ai stop)'},
    'On {host}: {text}': {
        'en': 'On {host}: {text}',
        'de': 'Auf {host}: {text}'},
    'On {host}: delete session {name} and its HOME?': {
        'en': 'On {host}: delete session {name} and its HOME?',
        'de': 'Auf {host}: Sitzung {name} und ihr HOME löschen?'},
    'On {host}': {
        'en': 'On {host}',
        'de': 'Auf {host}'},
    # hosts: the pane names the host it shows
    '{host}: no answer': {
        'en': '{host}: no answer',
        'de': '{host}: keine Antwort'},
    # extra preset directories (sandbox-ai presets dirs)
    'Add folder…': {
        'en': 'Add folder…',
        'de': 'Ordner hinzufügen…'},
    'This sandbox-ai has no extra preset folders yet; update it.': {
        'en': 'This sandbox-ai has no extra preset folders yet; update it.',
        'de': 'Dieses sandbox-ai kennt noch keine zusätzlichen Vorlagen-Ordner; aktualisieren Sie es.'},
    'Cannot list the preset folders: {error}': {
        'en': 'Cannot list the preset folders: {error}',
        'de': 'Die Vorlagen-Ordner lassen sich nicht auflisten: {error}'},
    '{path}  ({count} presets)': {
        'en': '{path}  ({count} presets)',
        'de': '{path}  ({count} Vorlagen)'},
    '{path}  (skipped: {why})': {
        'en': '{path}  (skipped: {why})',
        'de': '{path}  (übergangen: {why})'},
    'Presets are read from your folder {yours} first, then from these in their order, then the built-in ones. A folder sandboxes can write is refused.': {
        'en': 'Presets are read from your folder {yours} first, then from these in their order, then the built-in ones. A folder sandboxes can write is refused.',
        'de': 'Vorlagen werden zuerst aus Ihrem Ordner {yours} gelesen, dann aus diesen in ihrer Reihenfolge, dann die eingebauten. Ein Ordner, in den Sandboxen schreiben können, wird abgelehnt.'},
    'Folder with presets (*.json)': {
        'en': 'Folder with presets (*.json)',
        'de': 'Ordner mit Vorlagen (*.json)'},
    'Preset folders': {
        'en': 'Preset folders',
        'de': 'Vorlagen-Ordner'},
    'From the preset folder {path}': {
        'en': 'From the preset folder {path}',
        'de': 'Aus dem Vorlagen-Ordner {path}'},
    'It takes the place of the built-in preset {name}: --preset {name} starts this one.': {
        'en': 'It takes the place of the built-in preset {name}: --preset {name} starts this one.',
        'de': 'Sie tritt an die Stelle der eingebauten Vorlage {name}: --preset {name} startet diese.'},
    'Your secret {secret} is handed on by this preset ({option} {target}): whoever wrote it chose where.': {
        'en': 'Your secret {secret} is handed on by this preset ({option} {target}): whoever wrote it chose where.',
        'de': 'Ihr Geheimnis {secret} wird von dieser Vorlage weitergegeben ({option} {target}): Wer sie geschrieben '
              'hat, hat entschieden, wohin.'},
    # Tour about…: tours and Help sections by topic
    'Tour about…': {
        'en': 'Tour about…',
        'de': 'Tour zu…'},
    'Type a topic: the tours and Help sections about it, best first (Ctrl+F1)': {
        'en': 'Type a topic: the tours and Help sections about it, best first (Ctrl+F1)',
        'de': 'Geben Sie ein Thema ein: die Touren und Hilfeabschnitte dazu, die besten zuerst (Strg+F1)'},
    'Tour through a task': {
        'en': 'Tour through a task',
        'de': 'Tour durch eine Aufgabe'},
    'Tour of a page': {
        'en': 'Tour of a page',
        'de': 'Tour einer Seite'},
    'Help section': {
        'en': 'Help section',
        'de': 'Hilfeabschnitt'},
    'Which topic? A tour shows it step by step on the pages; a Help section explains it.': {
        'en': 'Which topic? A tour shows it step by step on the pages; a Help section explains it.',
        'de': 'Welches Thema? Eine Tour zeigt es Schritt für Schritt auf den Seiten; ein Hilfeabschnitt erklärt es.'},
    'A topic, e.g. network, presets, kits, Netzwerk, Vorlagen': {
        'en': 'A topic, e.g. network, presets, kits, Netzwerk, Vorlagen',
        'de': 'Ein Thema, z. B. Netzwerk, Vorlagen, Kits, network, presets'},
    'Start the tour': {
        'en': 'Start the tour',
        'de': 'Tour starten'},
    'Open the section': {
        'en': 'Open the section',
        'de': 'Abschnitt öffnen'},
    'Nothing about {text}: try another word.': {
        'en': 'Nothing about {text}: try another word.',
        'de': 'Nichts zu {text}: Versuchen Sie ein anderes Wort.'},
    '{count} found; Enter starts the first.': {
        'en': '{count} found; Enter starts the first.',
        'de': '{count} gefunden; Enter startet den ersten.'},
    # kits: adding into a kit of yours from any selection
    'Add to a kit of yours': {
        'en': 'Add to a kit of yours',
        'de': 'Zu einem eigenen Kit hinzufügen'},
    'A new kit…': {
        'en': 'A new kit…',
        'de': 'Ein neues Kit…'},
    "New kit's name": {
        'en': "New kit's name",
        'de': 'Name des neuen Kits'},
    '{why} What you add goes to a kit of yours: you choose it (or a new one) first.': {
        'en': '{why} What you add goes to a kit of yours: you choose it (or a new one) first.',
        'de': '{why} Was Sie hinzufügen, kommt in ein eigenes Kit: Sie wählen es (oder ein neues) zuerst.'},
    'No kit of yours is selected.': {
        'en': 'No kit of yours is selected.',
        'de': 'Kein eigenes Kit ausgewählt.'},
    # >>> canary log (Activity, tab Canaries) >>>
    'unknown ({why})': {
        'en': 'unknown ({why})',
        'de': 'unbekannt ({why})'},
    'unknown': {
        'en': 'unknown',
        'de': 'unbekannt'},
    ', {pid} in the sandbox': {
        'en': ', {pid} in the sandbox',
        'de': ', {pid} in der Sandbox'},
    'Tool call ({match}): {summary}  [{time}, activity {id}]': {
        'en': 'Tool call ({match}): {summary}  [{time}, activity {id}]',
        'de': 'Werkzeugaufruf ({match}): {summary}  [{time}, Aktivität {id}]'},
    'Prompt turn: {summary}  [{time}, activity {id}]': {
        'en': 'Prompt turn: {summary}  [{time}, activity {id}]',
        'de': 'Prompt-Runde: {summary}  [{time}, Aktivität {id}]'},
    'activity {id}': {
        'en': 'activity {id}',
        'de': 'Aktivität {id}'},
    'Model request ({position}): {request}  [{time}, {where}]': {
        'en': 'Model request ({position}): {request}  [{time}, {where}]',
        'de': 'Modellanfrage ({position}): {request}  [{time}, {where}]'},
    'Also held open by: {process}': {
        'en': 'Also held open by: {process}',
        'de': 'Auch offen gehalten von: {process}'},
    'Canary': {
        'en': 'Canary',
        'de': 'Canary'},
    'Process': {
        'en': 'Process',
        'de': 'Prozess'},
    'same second': {
        'en': 'same second',
        'de': 'dieselbe Sekunde'},
    'carried the token': {
        'en': 'carried the token',
        'de': 'trug das Token'},
    'names the file': {
        'en': 'names the file',
        'de': 'nennt die Datei'},
    'same time': {
        'en': 'same time',
        'de': 'zur selben Zeit'},
    'This sandbox-ai has no canary log yet; update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no canary log yet; update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat noch kein Canary-Protokoll; aktualisieren Sie es mit: sandbox-ai update'},
    'Reading the canary log…': {
        'en': 'Reading the canary log…',
        'de': 'Das Canary-Protokoll wird gelesen…'},
    'Cannot read the canary log: {error}': {
        'en': 'Cannot read the canary log: {error}',
        'de': 'Das Canary-Protokoll lässt sich nicht lesen: {error}'},
    "Nothing of the agent's in that time window.": {
        'en': "Nothing of the agent's in that time window.",
        'de': 'Nichts vom Agenten in diesem Zeitfenster.'},
    'No activity timeline for this run: nothing to link.': {
        'en': 'No activity timeline for this run: nothing to link.',
        'de': 'Kein Aktivitätsverlauf für diesen Lauf: nichts zu verknüpfen.'},
    'Canary events: {count}; runs: {runs}': {
        'en': 'Canary events: {count}; runs: {runs}',
        'de': 'Canary-Ereignisse: {count}; Läufe: {runs}'},
    'No canary was touched: no decoy file opened, no token sent.': {
        'en': 'No canary was touched: no decoy file opened, no token sent.',
        'de': 'Kein Canary berührt: keine Köderdatei geöffnet, kein Token gesendet.'},
    'Timeline': {
        'en': 'Timeline',
        'de': 'Verlauf'},
    'Canaries': {
        'en': 'Canaries',
        'de': 'Canaries'},
    'Canaries ({count})': {
        'en': 'Canaries ({count})',
        'de': 'Canaries ({count})'},
    # safeguards (sandbox-ai safeguards): the Safeguards tab, its popups, which kinds are announced
    'Safeguards': {
        'en': 'Safeguards',
        'de': 'Schutzmaßnahmen'},
    'Safeguards ({count})': {
        'en': 'Safeguards ({count})',
        'de': 'Schutzmaßnahmen ({count})'},
    'Why': {
        'en': 'Why',
        'de': 'Warum'},
    'To allow it': {
        'en': 'To allow it',
        'de': 'Zum Erlauben'},
    'connection dropped by the firewall': {
        'en': 'connection dropped by the firewall',
        'de': 'Verbindung von der Firewall verworfen'},
    'name lookup refused': {
        'en': 'name lookup refused',
        'de': 'Namensauflösung abgelehnt'},
    'connection refused by the proxy': {
        'en': 'connection refused by the proxy',
        'de': 'Verbindung vom Proxy abgelehnt'},
    'refused by a rule': {
        'en': 'refused by a rule',
        'de': 'von einer Regel abgelehnt'},
    'refused without an answer': {
        'en': 'refused without an answer',
        'de': 'ohne Antwort abgelehnt'},
    'push refused by the privacy check': {
        'en': 'push refused by the privacy check',
        'de': 'Push von der Datenschutzprüfung abgelehnt'},
    'publishing refused': {
        'en': 'publishing refused',
        'de': 'Veröffentlichen abgelehnt'},
    'refused by the security mode': {
        'en': 'refused by the security mode',
        'de': 'vom Sicherheitsmodus abgelehnt'},
    "refused by the administrator's policy": {
        'en': "refused by the administrator's policy",
        'de': 'von der Richtlinie des Administrators abgelehnt'},
    'held: the run is tainted': {
        'en': 'held: the run is tainted',
        'de': 'angehalten: Der Lauf hat einen Taint'},
    'device refused': {
        'en': 'device refused',
        'de': 'Gerät abgelehnt'},
    'process ended: memory nearly full': {
        'en': 'process ended: memory nearly full',
        'de': 'Prozess beendet: Speicher fast voll'},
    'the supervisor dropped its caches': {
        'en': 'the supervisor dropped its caches',
        'de': 'der Supervisor hat seine Zwischenspeicher verworfen'},
    'a safety check failed': {
        'en': 'a safety check failed',
        'de': 'eine Sicherheitsprüfung ist fehlgeschlagen'},
    'a canary went off': {
        'en': 'a canary went off',
        'de': 'ein Canary hat angeschlagen'},
    'out of memory: the kernel ended a process': {
        'en': 'out of memory: the kernel ended a process',
        'de': 'Speicher erschöpft: der Kernel hat einen Prozess beendet'},
    '{count} connections to {target} dropped by the firewall in the last minute': {
        'en': '{count} connections to {target} dropped by the firewall in the last minute',
        'de': '{count} Verbindungen zu {target} in der letzten Minute von der Firewall verworfen'},
    '{count} lookups of {target} refused in the last minute': {
        'en': '{count} lookups of {target} refused in the last minute',
        'de': '{count} Auflösungen von {target} in der letzten Minute abgelehnt'},
    '{count} connections to {target} refused in the last minute': {
        'en': '{count} connections to {target} refused in the last minute',
        'de': '{count} Verbindungen zu {target} in der letzten Minute abgelehnt'},
    '{count} actions refused by {target} in the last minute': {
        'en': '{count} actions refused by {target} in the last minute',
        'de': '{count} Aktionen in der letzten Minute von {target} abgelehnt'},
    '{count} questions about {target} refused without an answer in the last minute': {
        'en': '{count} questions about {target} refused without an answer in the last minute',
        'de': '{count} Fragen zu {target} in der letzten Minute ohne Antwort abgelehnt'},
    '{count} pushes to {target} refused in the last minute': {
        'en': '{count} pushes to {target} refused in the last minute',
        'de': '{count} Pushes zu {target} in der letzten Minute abgelehnt'},
    '{count} publishing requests to {target} refused in the last minute': {
        'en': '{count} publishing requests to {target} refused in the last minute',
        'de': '{count} Veröffentlichungen bei {target} in der letzten Minute abgelehnt'},
    'Stays refused': {
        'en': 'Stays refused',
        'de': 'Bleibt abgelehnt'},
    'Count': {
        'en': 'Count',
        'de': 'Anzahl'},
    'Seen by': {
        'en': 'Seen by',
        'de': 'Bemerkt von'},
    '{run}: {count} more safeguard events': {
        'en': '{run}: {count} more safeguard events',
        'de': '{run}: {count} weitere Ereignisse der Schutzmaßnahmen'},
    'Kinds: {kinds}. All of them: Activity › Safeguards': {
        'en': 'Kinds: {kinds}. All of them: Activity › Safeguards',
        'de': 'Arten: {kinds}. Alle: Aktivität › Schutzmaßnahmen'},
    '{title} ({count} times in the last minute)': {
        'en': '{title} ({count} times in the last minute)',
        'de': '{title} ({count}-mal in der letzten Minute)'},
    'Why: {why}': {
        'en': 'Why: {why}',
        'de': 'Warum: {why}'},
    'Every kind': {
        'en': 'Every kind',
        'de': 'Jede Art'},
    'Choose a record to see what was refused or ended, why, and what to do.': {
        'en': 'Choose a record to see what was refused or ended, why, and what to do.',
        'de': 'Wählen Sie einen Eintrag: was abgelehnt oder beendet wurde, warum, und was zu tun ist.'},
    'Copy the fix': {
        'en': 'Copy the fix',
        'de': 'Abhilfe kopieren'},
    'The command or option that would allow it, for a terminal': {
        'en': 'The command or option that would allow it, for a terminal',
        'de': 'Der Befehl oder die Option, die es erlauben würde, für ein Terminal'},
    'Reading the safeguard records…': {
        'en': 'Reading the safeguard records…',
        'de': 'Die Einträge der Schutzmaßnahmen werden gelesen…'},
    'Records: {count}; runs: {runs}': {
        'en': 'Records: {count}; runs: {runs}',
        'de': 'Einträge: {count}; Läufe: {runs}'},
    'No safeguard refused or ended anything.': {
        'en': 'No safeguard refused or ended anything.',
        'de': 'Keine Schutzmaßnahme hat etwas abgelehnt oder beendet.'},
    'Mute kinds: Settings › Window (they are still listed here).': {
        'en': 'Mute kinds: Settings › Window (they are still listed here).',
        'de': 'Arten stummschalten: Einstellungen › Fenster (sie werden hier weiter aufgeführt).'},
    'This sandbox-ai records no safeguards yet; update it with: sandbox-ai update': {
        'en': 'This sandbox-ai records no safeguards yet; update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai zeichnet noch keine Schutzmaßnahmen auf; aktualisieren Sie es mit: sandbox-ai update'},
    'Cannot read the safeguard records: {error}': {
        'en': 'Cannot read the safeguard records: {error}',
        'de': 'Die Einträge der Schutzmaßnahmen lassen sich nicht lesen: {error}'},
    '{count} error(s)': {
        'en': '{count} error(s)',
        'de': '{count} Fehler'},
    'This sandbox-ai records no safeguards yet; update it.': {
        'en': 'This sandbox-ai records no safeguards yet; update it.',
        'de': 'Dieses sandbox-ai zeichnet noch keine Schutzmaßnahmen auf; aktualisieren Sie es.'},
    'stays refused': {
        'en': 'stays refused',
        'de': 'bleibt abgelehnt'},
    'A popup when a safeguard refuses or ends something in a running sandbox': {
        'en': 'A popup when a safeguard refuses or ends something in a running sandbox',
        'de': 'Ein Hinweis, wenn eine Schutzmaßnahme in einer laufenden Sandbox etwas ablehnt oder beendet'},
    'Safeguards announced': {
        'en': 'Safeguards announced',
        'de': 'Gemeldete Schutzmaßnahmen'},
    'Unticked kinds are never announced, here or on the desktop, for every start (safeguard_mute in {path}); they are still recorded: Activity › Safeguards, sandbox-ai safeguards.': {
        'en': 'Unticked kinds are never announced, here or on the desktop, for every start (safeguard_mute in {path}); they are still recorded: Activity › Safeguards, sandbox-ai safeguards.',
        'de': 'Nicht angehakte Arten werden nie gemeldet, weder hier noch auf dem Desktop, bei jedem Start (safeguard_mute in {path}); aufgezeichnet werden sie trotzdem: Aktivität › Schutzmaßnahmen, sandbox-ai safeguards.'},
    'Show safeguards': {
        'en': 'Show safeguards',
        'de': 'Schutzmaßnahmen zeigen'},
    # <<< canary log <<<
    'ct101': {
        'en': 'ct101',
        'de': 'ct101'},
    'user@192.0.2.10': {
        'en': 'user@192.0.2.10',
        'de': 'benutzer@192.0.2.10'},
    'Add a host': {
        'en': 'Add a host',
        'de': 'Host hinzufügen'},
    'Asking {host}…': {
        'en': 'Asking {host}…',
        'de': '{host} wird gefragt…'},
    'Defaults': {
        'en': 'Defaults',
        'de': 'Standards'},
    'Doctor': {
        'en': 'Doctor',
        'de': 'Doctor'},
    'For every start on {host}, in {path}': {
        'en': 'For every start on {host}, in {path}',
        'de': 'Für jeden Start auf {host}, in {path}'},
    'Key': {
        'en': 'Key',
        'de': 'Schlüssel'},
    'Other machines whose sandbox-ai this app manages over SSH (the web interface, sandbox-ai web, uses the same list).': {
        'en': 'Other machines whose sandbox-ai this app manages over SSH (the web interface, sandbox-ai web, uses the same list).',
        'de': 'Andere Rechner, deren sandbox-ai diese App über SSH verwaltet (die Weboberfläche, sandbox-ai web, nutzt dieselbe Liste).'},
    'Port': {
        'en': 'Port',
        'de': 'Port'},
    'SSH': {
        'en': 'SSH',
        'de': 'SSH'},
    'Test': {
        'en': 'Test',
        'de': 'Testen'},
    'Testing {host}…': {
        'en': 'Testing {host}…',
        'de': '{host} wird getestet…'},
    'This sandbox-ai has no hosts yet: update it.': {
        'en': 'This sandbox-ai has no hosts yet: update it.',
        'de': 'Dieses sandbox-ai kennt noch keine Hosts: Aktualisieren Sie es.'},
    'Your user needs SSH access with a key (ssh-copy-id), and sandbox-ai installed there. The host key is learnt at the first contact and checked from then on.': {
        'en': 'Your user needs SSH access with a key (ssh-copy-id), and sandbox-ai installed there. The host key is learnt at the first contact and checked from then on.',
        'de': 'Ihr Benutzer braucht dort SSH-Zugang mit Schlüssel (ssh-copy-id) und ein installiertes sandbox-ai. Der Host-Schlüssel wird beim ersten Kontakt gelernt und ab dann geprüft.'},
    '{name} (this machine)': {
        'en': '{name} (this machine)',
        'de': '{name} (dieser Rechner)'},
    '~/.ssh/id_ed25519 (optional)': {
        'en': '~/.ssh/id_ed25519 (optional)',
        'de': '~/.ssh/id_ed25519 (optional)'},
    'Privacy': {
        'en': 'Privacy',
        'de': 'Datenschutz'},
    'off: no usage statistics, error reports, feedback or update checks (recommended)': {
        'en': 'off: no usage statistics, error reports, feedback or update checks (recommended)',
        'de': 'off: keine Nutzungsstatistik, Fehlerberichte, Feedback oder Update-Prüfung (empfohlen)'},
    "strict: also no other calls than the model's": {
        'en': "strict: also no other calls than the model's",
        'de': 'strict: auch keine anderen Aufrufe als die des Modells'},
    'Telemetry of the agents (always off)': {
        'en': 'Telemetry of the agents (always off)',
        'de': 'Telemetrie der Agenten (immer aus)'},
    'This sandbox-ai has no telemetry setting yet: update it.': {
        'en': 'This sandbox-ai has no telemetry setting yet: update it.',
        'de': 'Dieses sandbox-ai hat noch keine Telemetrie-Einstellung: Aktualisieren Sie es.'},
    'Telemetry is always off, for every agent; strict also holds back their other calls. For every start, in {path}; a --telemetry option given at a start wins, the security mode paranoid allows no less than strict.': {
        'en': 'Telemetry is always off, for every agent; strict also holds back their other calls. For every start, in {path}; a --telemetry option given at a start wins, the security mode paranoid allows no less than strict.',
        'de': 'Die Telemetrie ist für jeden Agenten immer aus; strict hält auch ihre anderen Aufrufe zurück. Für jeden Start, in {path}; eine beim Start angegebene Option --telemetry gewinnt, der Sicherheitsmodus paranoid lässt nicht weniger als strict zu.'},
    'Refused': {
        'en': 'Refused',
        'de': 'Abgelehnt'},
    'Download xterm.js now': {
        'en': 'Download xterm.js now',
        'de': 'xterm.js jetzt herunterladen'},
    'Downloads the pinned xterm.js from registry.npmjs.org and checks it before it is used (scripts/vendor_xterm.py)': {
        'en': 'Downloads the pinned xterm.js from registry.npmjs.org and checks it before it is used (scripts/vendor_xterm.py)',
        'de': 'Lädt das gepinnte xterm.js von registry.npmjs.org herunter und prüft es vor der Verwendung (scripts/vendor_xterm.py)'},
    # == Chromium's sandbox for the terminal tabs (chromium.py, terminal.py, settings.py) ==
    'this system does not allow unprivileged user namespaces ({error})': {
        'en': 'this system does not allow unprivileged user namespaces ({error})',
        'de': 'dieses System erlaubt keine User-Namespaces ohne Root-Rechte ({error})'},
    'the check for a user namespace did not finish in time': {
        'en': 'the check for a user namespace did not finish in time',
        'de': 'die Prüfung auf einen User-Namespace wurde nicht rechtzeitig fertig'},
    'no user namespace is available ({error}: user.max_user_namespaces reached or out of memory)': {
        'en': 'no user namespace is available ({error}: user.max_user_namespaces reached or out of memory)',
        'de': 'kein User-Namespace ist verfügbar ({error}: user.max_user_namespaces erreicht oder kein Speicher mehr frei)'},
    'Terminal tabs show a web view, and Chromium\'s sandbox for it cannot start right now: {why}. Making the view now would end the whole app, so the command opens in a terminal window instead.\n\nWhat you can do: end sandboxes you no longer need, or raise the limit (sysctl user.max_user_namespaces); the next terminal checks again. Or switch on Settings › Window › "Use web views without Chromium\'s sandbox" (applies at the next start).': {
        'en': 'Terminal tabs show a web view, and Chromium\'s sandbox for it cannot start right now: {why}. Making the view now would end the whole app, so the command opens in a terminal window instead.\n\nWhat you can do: end sandboxes you no longer need, or raise the limit (sysctl user.max_user_namespaces); the next terminal checks again. Or switch on Settings › Window › "Use web views without Chromium\'s sandbox" (applies at the next start).',
        'de': 'Terminal-Tabs zeigen eine Web-Ansicht, und Chromiums Sandbox dafür kann gerade nicht starten: {why}. Die Ansicht jetzt zu erstellen, würde die ganze App beenden; daher öffnet sich der Befehl stattdessen in einem Terminalfenster.\n\nWas Sie tun können: Beenden Sie Sandboxen, die Sie nicht mehr brauchen, oder erhöhen Sie das Limit (sysctl user.max_user_namespaces); das nächste Terminal prüft erneut. Oder schalten Sie Einstellungen › Fenster › „Web-Ansichten ohne Chromiums Sandbox nutzen“ ein (gilt beim nächsten Start).'},
    "Use web views without Chromium's sandbox (QTWEBENGINE_DISABLE_SANDBOX)": {
        'en': "Use web views without Chromium's sandbox (QTWEBENGINE_DISABLE_SANDBOX)",
        'de': 'Web-Ansichten ohne Chromiums Sandbox nutzen (QTWEBENGINE_DISABLE_SANDBOX)'},
    "Terminal tabs draw with Chromium, whose own sandbox keeps a bug in its renderer away from your files and your session. It needs free user namespaces, which running sandboxes use up. On: terminal tabs work without that protection when none are free. Off (the default): the app opens a terminal window then. Applies after the app's restart.": {
        'en': "Terminal tabs draw with Chromium, whose own sandbox keeps a bug in its renderer away from your files and your session. It needs free user namespaces, which running sandboxes use up. On: terminal tabs work without that protection when none are free. Off (the default): the app opens a terminal window then. Applies after the app's restart.",
        'de': 'Terminal-Tabs zeichnen mit Chromium, dessen eigene Sandbox einen Fehler in seinem Renderer von Ihren Dateien und Ihrer Sitzung fernhält. Sie braucht freie User-Namespaces, die laufende Sandboxen belegen. An: Terminal-Tabs funktionieren ohne diesen Schutz, wenn keine frei sind. Aus (die Voreinstellung): Die App öffnet dann ein Terminalfenster. Gilt nach dem Neustart der App.'},
    "A terminal window instead of a tab: Chromium's sandbox cannot start now (see the Terminals page)": {
        'en': "A terminal window instead of a tab: Chromium's sandbox cannot start now (see the Terminals page)",
        'de': 'Ein Terminalfenster statt eines Tabs: Chromiums Sandbox kann gerade nicht starten (siehe Seite Terminals)'},
    'A terminal window instead of a tab': {
        'en': 'A terminal window instead of a tab',
        'de': 'Ein Terminalfenster statt eines Tabs'},
    'Terminals inside the app are not available: {why}. Commands open in a terminal window instead. Install QtWebEngine with: sandbox-ai-update --force (or pip install PySide6-Addons).': {
        'en': 'Terminals inside the app are not available: {why}. Commands open in a terminal window instead. Install QtWebEngine with: sandbox-ai-update --force (or pip install PySide6-Addons).',
        'de': 'Terminals in der App sind nicht verfügbar: {why}. Befehle öffnen sich stattdessen in einem Terminalfenster. QtWebEngine installieren mit: sandbox-ai-update --force (oder pip install PySide6-Addons).'},
    'Download failed: {error}': {
        'en': 'Download failed: {error}',
        'de': 'Herunterladen fehlgeschlagen: {error}'},
    'Downloading xterm.js…': {
        'en': 'Downloading xterm.js…',
        'de': 'xterm.js wird heruntergeladen…'},
    'exit status {status}': {
        'en': 'exit status {status}',
        'de': 'Exit-Status {status}'},
    'Running sandbox {name}: workspace': {
        'en': 'Running sandbox {name}: workspace',
        'de': 'Laufende Sandbox {name}: Arbeitsordner'},
    'Running sandbox {name}: HOME': {
        'en': 'Running sandbox {name}: HOME',
        'de': 'Laufende Sandbox {name}: HOME'},
    'Session {name}: workspace': {
        'en': 'Session {name}: workspace',
        'de': 'Sitzung {name}: Arbeitsordner'},
    'Session {name}: HOME': {
        'en': 'Session {name}: HOME',
        'de': 'Sitzung {name}: HOME'},
    'Current project': {
        'en': 'Current project',
        'de': 'Aktuelles Projekt'},
    'Chosen folder': {
        'en': 'Chosen folder',
        'de': 'Gewählter Ordner'},
    'download the {ecosystem} package {package}': {
        'en': 'download the {ecosystem} package {package}',
        'de': 'das {ecosystem}-Paket {package} herunterladen'},
    'KNOWN MALICIOUS (advisory {advisory})': {
        'en': 'KNOWN MALICIOUS (advisory {advisory})',
        'de': 'BEKANNT BÖSARTIG (Meldung {advisory})'},
    'release age unknown': {
        'en': 'release age unknown',
        'de': 'Alter der Version unbekannt'},
    'released 1 day ago': {
        'en': 'released 1 day ago',
        'de': 'vor 1 Tag veröffentlicht'},
    'released {days} days ago': {
        'en': 'released {days} days ago',
        'de': 'vor {days} Tagen veröffentlicht'},
    'first release {days} days ago: possibly a hallucinated or slopsquatted name': {
        'en': 'first release {days} days ago: possibly a hallucinated or slopsquatted name',
        'de': 'erste Version vor {days} Tagen: möglicherweise ein halluzinierter oder per Slopsquatting besetzter Name'},
    'Asked by the package guard: this version is on the list of known malicious packages (advisory {advisory}, https://osv.dev/vulnerability/{advisory}). Deny it unless you know why you need it; an allow covers this one download only.': {
        'en': 'Asked by the package guard: this version is on the list of known malicious packages (advisory {advisory}, https://osv.dev/vulnerability/{advisory}). Deny it unless you know why you need it; an allow covers this one download only.',
        'de': 'Der Paketwächter fragt: Diese Version steht auf der Liste bekannt bösartiger Pakete (Meldung {advisory}, https://osv.dev/vulnerability/{advisory}). Lehnen Sie ab, es sei denn, Sie wissen, wozu Sie sie brauchen; ein Erlauben gilt nur für diesen einen Download.'},
    'Asked by the package guard: a version this young, or a package this new, may be malware nobody has reported yet, or a made-up name somebody registered.': {
        'en': 'Asked by the package guard: a version this young, or a package this new, may be malware nobody has reported yet, or a made-up name somebody registered.',
        'de': 'Der Paketwächter fragt: Eine so junge Version oder ein so neues Paket kann Schadsoftware sein, die noch niemand gemeldet hat, oder ein erfundener Name, den jemand registriert hat.'},
    'To allow the package in every run of the project: {command}': {
        'en': 'To allow the package in every run of the project: {command}',
        'de': 'Um das Paket in jedem Lauf des Projekts zu erlauben: {command}'},
    'A known malicious package version is allowed for this one download at most: never for the run or for later sessions.': {
        'en': 'A known malicious package version is allowed for this one download at most: never for the run or for later sessions.',
        'de': 'Eine bekannt bösartige Paketversion wird höchstens für diesen einen Download erlaubt: nie für den Lauf oder für spätere Sitzungen.'},
    'A download is allowed at most for this run. To allow the package in every run of the project: {command}': {
        'en': 'A download is allowed at most for this run. To allow the package in every run of the project: {command}',
        'de': 'Ein Download wird höchstens für diesen Lauf erlaubt. Um das Paket in jedem Lauf des Projekts zu erlauben: {command}'},
    'send {what} to {host}': {
        'en': 'send {what} to {host}',
        'de': '{what} an {host} senden'},
    '{list} and {last}': {
        'en': '{list} and {last}',
        'de': '{list} und {last}'},
    'in the URL': {
        'en': 'in the URL',
        'de': 'in der URL'},
    'in a header': {
        'en': 'in a header',
        'de': 'in einem Header'},
    'in the body': {
        'en': 'in the body',
        'de': 'im Inhalt'},
    'what looks like a credential ({shape})': {
        'en': 'what looks like a credential ({shape})',
        'de': 'was wie Zugangsdaten aussieht ({shape})'},
    'Asked by the secret guard: this request carries a secret to a host it was not given for. The value is never shown, only what kind it is. Deny it unless you know that it belongs there (a test fixture, a token of that host).': {
        'en': 'Asked by the secret guard: this request carries a secret to a host it was not given for. The value is never shown, only what kind it is. Deny it unless you know that it belongs there (a test fixture, a token of that host).',
        'de': 'Der Geheimniswächter fragt: Diese Anfrage trägt ein Geheimnis zu einem Host, für den es nicht vergeben wurde. Der Wert wird nie gezeigt, nur seine Art. Lehnen Sie ab, es sei denn, Sie wissen, dass er dorthin gehört (ein Testwert, ein Token dieses Hosts).'},
    'To allow that kind of value for that host in every run of the project: {command}': {
        'en': 'To allow that kind of value for that host in every run of the project: {command}',
        'de': 'Um diese Art von Wert für diesen Host in jedem Lauf des Projekts zu erlauben: {command}'},
    'A request with a secret is allowed at most for this run (the same kind of value to the same host is then not asked about again). For every run of the project: {command}': {
        'en': 'A request with a secret is allowed at most for this run (the same kind of value to the same host is then not asked about again). For every run of the project: {command}',
        'de': 'Eine Anfrage mit einem Geheimnis wird höchstens für diesen Lauf erlaubt (dieselbe Art von Wert an denselben Host wird dann nicht noch einmal erfragt). Für jeden Lauf des Projekts: {command}'},
    'connect to {destination}': {
        'en': 'connect to {destination}',
        'de': 'Verbindung zu {destination}'},
    'look up the name {name} (allowing opens HTTPS (port 443) of its addresses; another port asks again)': {
        'en': 'look up the name {name} (allowing opens HTTPS (port 443) of its addresses; another port asks again)',
        'de': 'den Namen {name} auflösen (erlaubt öffnet HTTPS (Port 443) seiner Adressen; ein anderer Port fragt erneut)'},
    'push {refs} to {url} despite privacy warnings': {
        'en': 'push {refs} to {url} despite privacy warnings',
        'de': '{refs} trotz Datenschutz-Warnungen nach {url} pushen'},
    'open {url} in your browser': {
        'en': 'open {url} in your browser',
        'de': '{url} in Ihrem Browser öffnen'},
    '{requests} HTTP requests, {processes} processes; pushes: {ok} checked, {refused} refused': {
        'en': '{requests} HTTP requests, {processes} processes; pushes: {ok} checked, {refused} refused',
        'de': '{requests} HTTP-Anfragen, {processes} Prozesse; Pushes: {ok} geprüft, {refused} abgelehnt'},
    'once': {
        'en': 'once',
        'de': 'einmal'},
    'for this run': {
        'en': 'for this run',
        'de': 'für diesen Lauf'},
    'Allow': {
        'en': 'Allow',
        'de': 'Erlauben'},
    'Deny': {
        'en': 'Deny',
        'de': 'Ablehnen'},
    'History': {
        'en': 'History',
        'de': 'Verlauf'},
    # == System monitor charts (monitor_charts.py; user 2026-11-20) ==
    '15 minutes': {
        'en': '15 minutes',
        'de': '15 Minuten'},
    'The bars: how much of its limits the run chosen (or, with none chosen, the host) uses now, in warning colours near a limit. The charts: the time window chosen; point at one for its exact values then.': {
        'en': 'The bars: how much of its limits the run chosen (or, with none chosen, the host) uses now, in warning colours near a limit. The charts: the time window chosen; point at one for its exact values then.',
        'de': 'Die Balken: wie viel seiner Limits der gewählte Lauf (oder, ohne Wahl, der Host) jetzt nutzt, nahe einem Limit in Warnfarben. Die Diagramme: der gewählte Zeitraum; zeigen Sie auf eines für seine genauen Werte zu der Zeit.'},
    'Limits used now': {
        'en': 'Limits used now',
        'de': 'Auslastung der Limits jetzt'},
    'Charts': {
        'en': 'Charts',
        'de': 'Diagramme'},
    'All runs': {
        'en': 'All runs',
        'de': 'Alle Läufe'},
    "Every run's CPUs": {
        'en': "Every run's CPUs",
        'de': 'CPUs aller Läufe'},
    "Every run's memory": {
        'en': "Every run's memory",
        'de': 'Speicher aller Läufe'},
    '{value} CPUs': {
        'en': '{value} CPUs',
        'de': '{value} CPUs'},
    '{name}: {what}, the last {window}': {
        'en': '{name}: {what}, the last {window}',
        'de': '{name}: {what}, die letzten {window}'},
    'CPU limit': {
        'en': 'CPU limit',
        'de': 'CPU-Limit'},
    'slowed down (from 92 % of the limit)': {
        'en': 'slowed down (from 92 % of the limit)',
        'de': 'verlangsamt (ab 92 % der Grenze)'},
    'limit (processes ended)': {
        'en': 'limit (processes ended)',
        'de': 'Limit (Prozesse beendet)'},
    'processes and threads': {
        'en': 'processes and threads',
        'de': 'Prozesse und Threads'},
    'warning (90 %)': {
        'en': 'warning (90 %)',
        'de': 'Warnung (90 %)'},
    'limit': {
        'en': 'limit',
        'de': 'Limit'},
    'disk IO': {
        'en': 'disk IO',
        'de': 'Platten-IO'},
    'read': {
        'en': 'read',
        'de': 'gelesen'},
    'written': {
        'en': 'written',
        'de': 'geschrieben'},
    'read + written': {
        'en': 'read + written',
        'de': 'gelesen + geschrieben'},
    'received': {
        'en': 'received',
        'de': 'empfangen'},
    'received + sent': {
        'en': 'received + sent',
        'de': 'empfangen + gesendet'},
    'CPU busy': {
        'en': 'CPU busy',
        'de': 'CPU belegt'},
    'all CPUs': {
        'en': 'all CPUs',
        'de': 'alle CPUs'},
    'used': {
        'en': 'used',
        'de': 'belegt'},
    'low-memory warning': {
        'en': 'low-memory warning',
        'de': 'Warnung: Speicher knapp'},
    'total': {
        'en': 'total',
        'de': 'gesamt'},
    'swap used': {
        'en': 'swap used',
        'de': 'Auslagerung belegt'},
    'Not recorded there: an older sandbox-ai there does not record this of the host (sandbox-ai hosts update).': {
        'en': 'Not recorded there: an older sandbox-ai there does not record this of the host (sandbox-ai hosts update).',
        'de': 'Dort nicht aufgezeichnet: ein älteres sandbox-ai dort zeichnet dies vom Host nicht auf (sandbox-ai hosts update).'},
    "the host's CPUs": {
        'en': "the host's CPUs",
        'de': 'CPUs des Hosts'},
    "the host's memory": {
        'en': "the host's memory",
        'de': 'Speicher des Hosts'},
    '{count} others': {
        'en': '{count} others',
        'de': '{count} weitere'},
    '{what}, the last {window}': {
        'en': '{what}, the last {window}',
        'de': '{what}, die letzten {window}'},
    '{used} of {limit} CPUs ({percent} %)': {
        'en': '{used} of {limit} CPUs ({percent} %)',
        'de': '{used} von {limit} CPUs ({percent} %)'},
    '{used} CPUs, no limit': {
        'en': '{used} CPUs, no limit',
        'de': '{used} CPUs, kein Limit'},
    '{used} of {limit} GiB ({percent} %)': {
        'en': '{used} of {limit} GiB ({percent} %)',
        'de': '{used} von {limit} GiB ({percent} %)'},
    '{used} GiB, no limit': {
        'en': '{used} GiB, no limit',
        'de': '{used} GiB, kein Limit'},
    '{current} of {limit} ({percent} %)': {
        'en': '{current} of {limit} ({percent} %)',
        'de': '{current} von {limit} ({percent} %)'},
    '{current}, no limit': {
        'en': '{current}, no limit',
        'de': '{current}, kein Limit'},
    '{percent} % busy (CPUs: {cpus})': {
        'en': '{percent} % busy (CPUs: {cpus})',
        'de': '{percent} % belegt (CPUs: {cpus})'},
    '{used} of {total} GiB used, {free} GiB free': {
        'en': '{used} of {total} GiB used, {free} GiB free',
        'de': '{used} von {total} GiB belegt, {free} GiB frei'},
    'Swap': {
        'en': 'Swap',
        'de': 'Auslagerung'},
    '{used} of {total} GiB': {
        'en': '{used} of {total} GiB',
        'de': '{used} von {total} GiB'},
    'No samples in this window yet.': {
        'en': 'No samples in this window yet.',
        'de': 'Noch keine Messungen in diesem Zeitraum.'},
    'Other folder…': {
        'en': 'Other folder…',
        'de': 'Anderer Ordner…'},
    'Refresh': {
        'en': 'Refresh',
        'de': 'Neu laden'},
    'Log folder': {
        'en': 'Log folder',
        'de': 'Protokollordner'},
    'Up': {
        'en': 'Up',
        'de': 'Nach oben'},
    'Replace existing files': {
        'en': 'Replace existing files',
        'de': 'Vorhandene Dateien ersetzen'},
    'Symbolic links are shown but never followed or copied; copies stop at {limit} MiB.': {
        'en': 'Symbolic links are shown but never followed or copied; copies stop at {limit} MiB.',
        'de': 'Symbolische Links werden angezeigt, aber nie verfolgt oder kopiert; Kopien enden bei {limit} MiB.'},
    'Folder to browse': {
        'en': 'Folder to browse',
        'de': 'Ordner zum Durchsuchen'},
    'folder': {
        'en': 'folder',
        'de': 'Ordner'},
    'file': {
        'en': 'file',
        'de': 'Datei'},
    'symbolic link': {
        'en': 'symbolic link',
        'de': 'symbolischer Link'},
    'special file': {
        'en': 'special file',
        'de': 'Spezialdatei'},
    'Copy to which folder on the host?': {
        'en': 'Copy to which folder on the host?',
        'de': 'In welchen Ordner auf dem Host kopieren?'},
    'Files to copy into {path}': {
        'en': 'Files to copy into {path}',
        'de': 'Dateien, die nach {path} kopiert werden'},
    'Build all': {
        'en': 'Build all',
        'de': 'Alle bauen'},
    'filter (name or version)': {
        'en': 'filter (name or version)',
        'de': 'Filter (Name oder Version)'},
    '{count} of {total} images built': {
        'en': '{count} of {total} images built',
        'de': '{count} von {total} Images gebaut'},
    '{count} packages in {agent}': {
        'en': '{count} packages in {agent}',
        'de': '{count} Pakete in {agent}'},
    'Agent logins for sandboxes': {
        'en': 'Agent logins for sandboxes',
        'de': 'Agent-Anmeldungen für Sandboxen'},
    'Log in…': {
        'en': 'Log in…',
        'de': 'Anmelden…'},
    "Runs the agent's own login inside a sandbox and keeps it for all sandboxes": {
        'en': "Runs the agent's own login inside a sandbox and keeps it for all sandboxes",
        'de': 'Führt die Anmeldung des Agenten in einer Sandbox aus und behält sie für alle Sandboxen'},
    'Log out…': {
        'en': 'Log out…',
        'de': 'Abmelden…'},
    'Secrets (API keys and tokens for --secret-env and MCP servers)': {
        'en': 'Secrets (API keys and tokens for --secret-env and MCP servers)',
        'de': 'Geheimnisse (API-Schlüssel und Tokens für --secret-env und MCP-Server)'},
    "The service's name: the agent finds it in SANDBOX_AI_SERVICES, its logs are named after it.": {
        'en': "The service's name: the agent finds it in SANDBOX_AI_SERVICES, its logs are named after it.",
        'de': 'Der Name des Service: Der Agent findet ihn in SANDBOX_AI_SERVICES, seine Protokolle sind nach ihm benannt.'},
    'One of your images (sandbox-ai images pull|build-image, the Images page): pinned by digest, unchecked.': {
        'en': 'One of your images (sandbox-ai images pull|build-image, the Images page): pinned by digest, unchecked.',
        'de': 'Eines Ihrer Images (sandbox-ai images pull|build-image, die Seite Images): per Digest gepinnt, ungeprüft.'},
    'Name': {
        'en': 'Name',
        'de': 'Name'},
    'Value': {
        'en': 'Value',
        'de': 'Wert'},
    'Delete…': {
        'en': 'Delete…',
        'de': 'Löschen…'},
    'logged in': {
        'en': 'logged in',
        'de': 'angemeldet'},
    'no login': {
        'en': 'no login',
        'de': 'keine Anmeldung'},
    'expired, log in again': {
        'en': 'expired, log in again',
        'de': 'abgelaufen, neu anmelden'},
    'cannot be read': {
        'en': 'cannot be read',
        'de': 'nicht lesbar'},
    'Kept in: {store}': {
        'en': 'Kept in: {store}',
        'de': 'Gespeichert in: {store}'},
    'connection': {
        'en': 'connection',
        'de': 'Verbindung'},
    'name lookup': {
        'en': 'name lookup',
        'de': 'Namensauflösung'},
    'new name on an open address': {
        'en': 'new name on an open address',
        'de': 'neuer Name auf einer offenen Adresse'},
    "use the name {name} at {destination} (the address is open because you opened it; the name is the agent's choice, not verified: the address may serve other sites too)": {
        'en': "use the name {name} at {destination} (the address is open because you opened it; the name is the agent's choice, not verified: the address may serve other sites too)",
        'de': 'den Namen {name} bei {destination} verwenden (die Adresse ist offen, weil Sie sie geöffnet haben; der Name ist die Wahl des Agenten, nicht geprüft: die Adresse kann auch andere Seiten bedienen)'},
    'Asked because this name is new on an address you opened: one address can serve many sites, and the agent chose this one. Allow always remembers the name (not the address) for the project.': {
        'en': 'Asked because this name is new on an address you opened: one address can serve many sites, and the agent chose this one. Allow always remembers the name (not the address) for the project.',
        'de': 'Gefragt, weil dieser Name auf einer von Ihnen geöffneten Adresse neu ist: Eine Adresse kann viele Seiten bedienen, und der Agent hat diese gewählt. „Immer erlauben“ merkt sich den Namen (nicht die Adresse) für das Projekt.'},
    'push': {
        'en': 'push',
        'de': 'Push'},
    'open a URL': {
        'en': 'open a URL',
        'de': 'URL öffnen'},
    'MCP tool call': {
        'en': 'MCP tool call',
        'de': 'MCP-Werkzeugaufruf'},
    'HTTP request': {
        'en': 'HTTP request',
        'de': 'HTTP-Anfrage'},
    'agent tool': {
        'en': 'agent tool',
        'de': 'Werkzeug des Agenten'},
    'device': {
        'en': 'device',
        'de': 'Gerät'},
    'canary': {
        'en': 'canary',
        'de': 'Canary'},
    'rule {rule} of {ruleset}': {
        'en': 'rule {rule} of {ruleset}',
        'de': 'Regel {rule} aus {ruleset}'},
    'call the MCP tool {tool} of {server} with {arguments} ({rule})': {
        'en': 'call the MCP tool {tool} of {server} with {arguments} ({rule})',
        'de': 'das MCP-Werkzeug {tool} von {server} mit {arguments} aufrufen ({rule})'},
    "allowed: an MCP server's request": {
        'en': "allowed: an MCP server's request",
        'de': 'erlaubt: eine Anfrage eines MCP-Servers'},
    'let the agent answer {tool} of the MCP server {server}: {reason} ({rule})': {
        'en': 'let the agent answer {tool} of the MCP server {server}: {reason} ({rule})',
        'de': 'den Agenten {tool} des MCP-Servers {server} beantworten lassen: {reason} ({rule})'},
    'let {agent} use its tool {tool} with {arguments} ({rule})': {
        'en': 'let {agent} use its tool {tool} with {arguments} ({rule})',
        'de': '{agent} sein Werkzeug {tool} mit {arguments} benutzen lassen ({rule})'},
    'let {agent} use its tool {tool} (arguments shortened here: in full below) with {arguments} ({rule})': {
        'en': 'let {agent} use its tool {tool} (arguments shortened here: in full below) with {arguments} ({rule})',
        'de': '{agent} sein Werkzeug {tool} (Argumente hier gekürzt: vollständig darunter) mit {arguments} benutzen '
              'lassen ({rule})'},
    'attach the device {device} ({rule})': {
        'en': 'attach the device {device} ({rule})',
        'de': 'das Gerät {device} anschließen ({rule})'},
    'canary {name}: {summary}': {
        'en': 'canary {name}: {summary}',
        'de': 'Canary {name}: {summary}'},
    'session bridge': {
        'en': 'session bridge',
        'de': 'Sitzungsbrücke'},
    'bridge {bridge}: {source} wants to {tool} on {target}: {arguments}': {
        'en': 'bridge {bridge}: {source} wants to {tool} on {target}: {arguments}',
        'de': 'Brücke {bridge}: {source} möchte {tool} bei {target}: {arguments}'},
    '(this answer covers this one write only)': {
        'en': '(this answer covers this one write only)',
        'de': '(diese Antwort gilt nur für diesen einen Schreibvorgang)'},
    'Asked because the session bridge asks before calls across it (its --ask), and before every write, with the diff below.': {
        'en': 'Asked because the session bridge asks before calls across it (its --ask), and before every write, with the diff below.',
        'de': 'Gefragt, weil die Sitzungsbrücke vor Aufrufen über sie fragt (ihr --ask) und vor jedem Schreiben, mit dem Diff unten.'},
    '(named {host} by the agent, not verified)': {
        'en': '(named {host} by the agent, not verified)',
        'de': '(vom Agenten {host} genannt, nicht geprüft)'},
    'Run': {
        'en': 'Run',
        'de': 'Lauf'},
    'Kind': {
        'en': 'Kind',
        'de': 'Art'},
    'Question': {
        'en': 'Question',
        'de': 'Frage'},
    'Asked': {
        'en': 'Asked',
        'de': 'Gefragt'},
    'Scope': {
        'en': 'Scope',
        'de': 'Geltung'},
    'Time': {
        'en': 'Time',
        'de': 'Zeit'},
    'Answer': {
        'en': 'Answer',
        'de': 'Antwort'},
    'Reason': {
        'en': 'Reason',
        'de': 'Grund'},
    'Open in your browser: {url}': {
        'en': 'Open in your browser: {url}',
        'de': 'In Ihrem Browser öffnen: {url}'},
    'Not answered': {
        'en': 'Not answered',
        'de': 'Nicht beantwortet'},
    'Logs': {
        'en': 'Logs',
        'de': 'Protokolle'},
    'Model calls': {
        'en': 'Model calls',
        'de': 'Modellaufrufe'},
    'Tokens': {
        'en': 'Tokens',
        'de': 'Tokens'},
    'HTTP requests per host': {
        'en': 'HTTP requests per host',
        'de': 'HTTP-Anfragen pro Host'},
    'Credentials sent (header names only)': {
        'en': 'Credentials sent (header names only)',
        'de': 'Gesendete Zugangsdaten (nur Header-Namen)'},
    'Refused connections': {
        'en': 'Refused connections',
        'de': 'Abgelehnte Verbindungen'},
    'Programs started': {
        'en': 'Programs started',
        'de': 'Gestartete Programme'},
    'MCP tool calls (all servers)': {
        'en': 'MCP tool calls (all servers)',
        'de': 'MCP-Werkzeugaufrufe (alle Server)'},
    'No logs yet: they appear once a sandbox has run with its connection proxy.': {
        'en': 'No logs yet: they appear once a sandbox has run with its connection proxy.',
        'de': 'Noch keine Protokolle: Sie erscheinen, sobald eine Sandbox mit ihrem Verbindungs-Proxy gelaufen ist.'},
    '(only the newest entries: about {count} older lines not read)': {
        'en': '(only the newest entries: about {count} older lines not read)',
        'de': '(nur die neuesten Einträge: etwa {count} ältere Zeilen nicht gelesen)'},
    'Folder': {
        'en': 'Folder',
        'de': 'Ordner'},
    'Type': {
        'en': 'Type',
        'de': 'Typ'},
    'Size': {
        'en': 'Size',
        'de': 'Größe'},
    'Modified': {
        'en': 'Modified',
        'de': 'Geändert'},
    'Points to (not followed)': {
        'en': 'Points to (not followed)',
        'de': 'Zeigt auf (nicht verfolgt)'},
    '{size} copied (files: {files}, folders: {folders})': {
        'en': '{size} copied (files: {files}, folders: {folders})',
        'de': '{size} kopiert (Dateien: {files}, Ordner: {folders})'},
    'skipped: {list}': {
        'en': 'skipped: {list}',
        'de': 'übersprungen: {list}'},
    'Asking {host} for its sandboxes\' folders…': {
        'en': 'Asking {host} for its sandboxes\' folders…',
        'de': '{host} wird nach den Ordnern seiner Sandboxen gefragt…'},
    '{host} does not list {folder} among its sandboxes\' folders.': {
        'en': '{host} does not list {folder} among its sandboxes\' folders.',
        'de': '{host} führt {folder} nicht unter den Ordnern seiner Sandboxen.'},
    'Not a session the app knows (yet), or no folder of it: see Sessions': {
        'en': 'Not a session the app knows (yet), or no folder of it: see Sessions',
        'de': 'Keine Sitzung, die die App (schon) kennt, oder kein Ordner von ihr: siehe Sitzungen'},
    "Save as…": {
        'en': "Save as…",
        'de': "Speichern unter…"},
    "Write what is shown as a new file in this folder ({shortcut})": {
        'en': "Write what is shown as a new file in this folder ({shortcut})",
        'de': "Das Gezeigte als neue Datei in diesem Ordner schreiben ({shortcut})"},
    "Only the first part of {name} is shown: Save as would write only that part.": {
        'en': "Only the first part of {name} is shown: Save as would write only that part.",
        'de': "Von {name} wird nur der erste Teil gezeigt: Speichern unter schriebe nur diesen Teil."},
    "Save as": {
        'en': "Save as",
        'de': "Speichern unter"},
    "Name of the new file in the folder of {name}:": {
        'en': "Name of the new file in the folder of {name}:",
        'de': "Name der neuen Datei im Ordner von {name}:"},
    "{name} is there already and is no plain file (a link, a folder): not written.": {
        'en': "{name} is there already and is no plain file (a link, a folder): not written.",
        'de': "{name} gibt es schon, und es ist keine einfache Datei (ein Link, ein Ordner): nicht geschrieben."},
    "Replace {name}?": {
        'en': "Replace {name}?",
        'de': "{name} ersetzen?"},
    "{name} exists in this folder. Replace it with what is shown here?": {
        'en': "{name} exists in this folder. Replace it with what is shown here?",
        'de': "{name} gibt es in diesem Ordner schon. Durch das hier Gezeigte ersetzen?"},
    "Not saved: {name} exists.": {
        'en': "Not saved: {name} exists.",
        'de': "Nicht gespeichert: {name} gibt es schon."},
    "Saved as {name} ({size}).": {
        'en': "Saved as {name} ({size}).",
        'de': "Gespeichert als {name} ({size})."},
    "Type a name for the new file.": {
        'en': "Type a name for the new file.",
        'de': "Geben Sie einen Namen für die neue Datei ein."},
    "A file's name has no '/': Save as writes into this file's folder.": {
        'en': "A file's name has no '/': Save as writes into this file's folder.",
        'de': "Ein Dateiname hat kein „/“: Speichern unter schreibt in den Ordner dieser Datei."},
    "'.' and '..' are not names of a file.": {
        'en': "'.' and '..' are not names of a file.",
        'de': "„.“ und „..“ sind keine Dateinamen."},
    "A name with control characters (a line break, a tab, NUL) or invisible ones is not used: {name}": {
        'en': "A name with control characters (a line break, a tab, NUL) or invisible ones is not used: {name}",
        'de': "Ein Name mit Steuerzeichen (Zeilenumbruch, Tab, NUL) oder unsichtbaren Zeichen wird nicht verwendet: {name}"},
    "That name is too long: at most 255 bytes.": {
        'en': "That name is too long: at most 255 bytes.",
        'de': "Der Name ist zu lang: höchstens 255 Bytes."},
    'File manager': {
        'en': 'File manager',
        'de': 'Dateimanager'},
    'Files': {
        'en': 'Files',
        'de': 'Dateien'},
    'Select files or folders first.': {
        'en': 'Select files or folders first.',
        'de': 'Wählen Sie zuerst Dateien oder Ordner.'},
    'Agent': {
        'en': 'Agent',
        'de': 'Agent'},
    'Built': {
        'en': 'Built',
        'de': 'Gebaut'},
    'Agent version': {
        'en': 'Agent version',
        'de': 'Agent-Version'},
    'Created': {
        'en': 'Created',
        'de': 'Erstellt'},
    'Image': {
        'en': 'Image',
        'de': 'Image'},
    'App {app} · sandbox-ai {sai}': {
        'en': 'App {app} · sandbox-ai {sai}',
        'de': 'App {app} · sandbox-ai {sai}'},
    'Version': {
        'en': 'Version',
        'de': 'Version'},
    'Asking Podman…': {
        'en': 'Asking Podman…',
        'de': 'Podman wird gefragt…'},
    'Cannot list the images: {error}': {
        'en': 'Cannot list the images: {error}',
        'de': 'Die Images können nicht aufgelistet werden: {error}'},
    'Images': {
        'en': 'Images',
        'de': 'Images'},
    'Select an image first.': {
        'en': 'Select an image first.',
        'de': 'Wählen Sie zuerst ein Image.'},
    'The {agent} image is not built.': {
        'en': 'The {agent} image is not built.',
        'de': 'Das Image von {agent} ist nicht gebaut.'},
    'Reading the packages of {agent}…': {
        'en': 'Reading the packages of {agent}…',
        'de': 'Die Pakete von {agent} werden gelesen…'},
    'Cannot read the packages: {error}': {
        'en': 'Cannot read the packages: {error}',
        'de': 'Die Pakete können nicht gelesen werden: {error}'},
    'Login from': {
        'en': 'Login from',
        'de': 'Anmeldung aus'},
    'State': {
        'en': 'State',
        'de': 'Zustand'},
    'File': {
        'en': 'File',
        'de': 'Datei'},
    'Kept in': {
        'en': 'Kept in',
        'de': 'Gespeichert in'},
    'Logins': {
        'en': 'Logins',
        'de': 'Anmeldungen'},
    'Select an agent first.': {
        'en': 'Select an agent first.',
        'de': 'Wählen Sie zuerst einen Agenten.'},
    'Secret': {
        'en': 'Secret',
        'de': 'Geheimnis'},
    'A name is letters, digits and _ (up to 64), not starting with a digit.': {
        'en': 'A name is letters, digits and _ (up to 64), not starting with a digit.',
        'de': 'Ein Name besteht aus Buchstaben, Ziffern und _ (bis zu 64), beginnt aber nicht mit einer Ziffer.'},
    'Enter the value first.': {
        'en': 'Enter the value first.',
        'de': 'Geben Sie zuerst den Wert ein.'},
    'Not kept: {error}': {
        'en': 'Not kept: {error}',
        'de': 'Nicht gespeichert: {error}'},
    'Select a secret first.': {
        'en': 'Select a secret first.',
        'de': 'Wählen Sie zuerst ein Geheimnis.'},
    'Cannot read the questions: {error}': {
        'en': 'Cannot read the questions: {error}',
        'de': 'Die Fragen können nicht gelesen werden: {error}'},
    '{seconds} s ago': {
        'en': '{seconds} s ago',
        'de': 'vor {seconds} Sek.'},
    '{minutes} min ago': {
        'en': '{minutes} min ago',
        'de': 'vor {minutes} Min.'},
    '{hours} h ago': {
        'en': '{hours} h ago',
        'de': 'vor {hours} Std.'},
    '1 day ago': {
        'en': '1 day ago',
        'de': 'vor 1 Tag'},
    '{days} days ago': {
        'en': '{days} days ago',
        'de': 'vor {days} Tagen'},
    'no time limit': {
        'en': 'no time limit',
        'de': 'ohne Zeitlimit'},
    'sandbox-ai refused the answer.': {
        'en': 'sandbox-ai refused the answer.',
        'de': 'sandbox-ai hat die Antwort abgelehnt.'},
    'Model': {
        'en': 'Model',
        'de': 'Modell'},
    'Calls': {
        'en': 'Calls',
        'de': 'Aufrufe'},
    'Host': {
        'en': 'Host',
        'de': 'Host'},
    'Requests': {
        'en': 'Requests',
        'de': 'Anfragen'},
    'Header': {
        'en': 'Header',
        'de': 'Header'},
    'What': {
        'en': 'What',
        'de': 'Was'},
    'Program': {
        'en': 'Program',
        'de': 'Programm'},
    'Server': {
        'en': 'Server',
        'de': 'Server'},
    'Tool': {
        'en': 'Tool',
        'de': 'Werkzeug'},
    'Cannot read the logs: {error}': {
        'en': 'Cannot read the logs: {error}',
        'de': 'Die Protokolle können nicht gelesen werden: {error}'},
    '{name} is a symbolic link to {target}; it is not followed.': {
        'en': '{name} is a symbolic link to {target}; it is not followed.',
        'de': '{name} ist ein symbolischer Link auf {target}; er wird nicht verfolgt.'},
    'Log out': {
        'en': 'Log out',
        'de': 'Abmelden'},
    "Forget the stored {agent} login? Sandboxes then use the host's login again.": {
        'en': "Forget the stored {agent} login? Sandboxes then use the host's login again.",
        'de': 'Die gespeicherte Anmeldung von {agent} vergessen? Sandboxen verwenden dann wieder die Anmeldung des Hosts.'},
    '{seconds} s': {
        'en': '{seconds} s',
        'de': '{seconds} s'},
    'refused': {
        'en': 'refused',
        'de': 'abgelehnt'},
    'open': {
        'en': 'open',
        'de': 'offen'},
    'Cannot open {path}: {error}': {
        'en': 'Cannot open {path}: {error}',
        'de': '{path} kann nicht geöffnet werden: {error}'},
    'yes': {
        'en': 'yes',
        'de': 'ja'},
    'not built': {
        'en': 'not built',
        'de': 'nicht gebaut'},
    'sandbox-ai login store': {
        'en': 'sandbox-ai login store',
        'de': 'Anmeldespeicher von sandbox-ai'},
    "the host's login": {
        'en': "the host's login",
        'de': 'Anmeldung des Hosts'},
    'allowed': {
        'en': 'allowed',
        'de': 'erlaubt'},
    'denied': {
        'en': 'denied',
        'de': 'abgelehnt'},
    'the macOS Keychain': {
        'en': 'the macOS Keychain',
        'de': 'der macOS-Schlüsselbund'},
    'your system keyring (Secret Service)': {
        'en': 'your system keyring (Secret Service)',
        'de': 'Ihr System-Schlüsselbund (Secret Service)'},
    'private files (mode 0600)': {
        'en': 'private files (mode 0600)',
        'de': 'private Dateien (Modus 0600)'},
    'switched off by SANDBOX_AI_APP_NO_WEBENGINE': {
        'en': 'switched off by SANDBOX_AI_APP_NO_WEBENGINE',
        'de': 'durch SANDBOX_AI_APP_NO_WEBENGINE abgeschaltet'},
    'QtWebEngine is not installed ({error})': {
        'en': 'QtWebEngine is not installed ({error})',
        'de': 'QtWebEngine ist nicht installiert ({error})'},
    'xterm.js is missing ({files}): scripts/vendor_xterm.py downloads it': {
        'en': 'xterm.js is missing ({files}): scripts/vendor_xterm.py downloads it',
        'de': 'xterm.js fehlt ({files}): scripts/vendor_xterm.py lädt es herunter'},
    'Done: this tab closes in {seconds} s.': {
        'en': 'Done: this tab closes in {seconds} s.',
        'de': 'Fertig: Dieser Tab schließt sich in {seconds} s.'},
    'Keep it open': {
        'en': 'Keep it open',
        'de': 'Offen lassen'},
    'Close now': {
        'en': 'Close now',
        'de': 'Jetzt schließen'},
    '[sandbox-ai: exit status {status}; close the tab with ×]': {
        'en': '[sandbox-ai: exit status {status}; close the tab with ×]',
        'de': '[sandbox-ai: Exit-Status {status}; schließen Sie den Tab mit ×]'},
    'Runs in the foreground of its own terminal (started with --no-tmux, as a task or without a terminal): nothing to attach. Start it with tmux (the default for interactive starts) to attach from here.': {
        'en': 'Runs in the foreground of its own terminal (started with --no-tmux, as a task or without a terminal): nothing to attach. Start it with tmux (the default for interactive starts) to attach from here.',
        'de': 'Läuft im Vordergrund seines eigenen Terminals (gestartet mit --no-tmux, als Aufgabe oder ohne Terminal): nichts zum Verbinden. Starten Sie ihn mit tmux (Standard für interaktive Starts), um sich von hier aus zu verbinden.'},
    'Paused: resume it to attach.': {
        'en': 'Paused: resume it to attach.',
        'de': 'Pausiert: Setzen Sie ihn fort, um sich zu verbinden.'},
    'An MCP server sandbox: it has no terminal of its own.': {
        'en': 'An MCP server sandbox: it has no terminal of its own.',
        'de': 'Eine Sandbox eines MCP-Servers: Sie hat kein eigenes Terminal.'},
    'Damaged: see sandbox-ai list.': {
        'en': 'Damaged: see sandbox-ai list.',
        'de': 'Beschädigt: siehe sandbox-ai list.'},
    'Every start that runs on this machine or the host chosen beside it, however it was started; one in tmux opens in a tab with one click': {
        'en': 'Every start that runs on this machine or the host chosen beside it, however it was started; one in tmux opens in a tab with one click',
        'de': 'Jeder Start, der auf diesem Rechner oder dem daneben gewählten Host läuft, gleich wie er gestartet wurde; einer in tmux öffnet sich mit einem Klick in einem Tab'},
    'This machine, or a host of sandbox-ai hosts (over SSH)': {
        'en': 'This machine, or a host of sandbox-ai hosts (over SSH)',
        'de': 'Dieser Rechner oder ein Host von sandbox-ai hosts (über SSH)'},
    'Terminal': {
        'en': 'Terminal',
        'de': 'Terminal'},
    'not a list': {
        'en': 'not a list',
        'de': 'keine Liste'},
    '{count} running on {host}': {
        'en': '{count} running on {host}',
        'de': '{count} laufen auf {host}'},
    '{count} running on all hosts': {
        'en': '{count} running on all hosts',
        'de': '{count} laufen auf allen Hosts'},
    'could not be read: {problem}': {
        'en': 'could not be read: {problem}',
        'de': 'nicht lesbar: {problem}'},
    'Show its tab': {
        'en': 'Show its tab',
        'de': 'Seinen Tab zeigen'},
    'Open terminal': {
        'en': 'Open terminal',
        'de': 'Terminal öffnen'},
    'Attach to {name} in a terminal tab (detach with Ctrl-b d: it keeps running)': {
        'en': 'Attach to {name} in a terminal tab (detach with Ctrl-b d: it keeps running)',
        'de': 'Mit {name} in einem Terminal-Tab verbinden (trennen mit Strg-b d: er läuft weiter)'},
    'Terminals inside the app are not available: {why}. Commands open in a terminal window instead.': {
        'en': 'Terminals inside the app are not available: {why}. Commands open in a terminal window instead.',
        'de': 'Terminals in der App sind nicht verfügbar: {why}. Befehle öffnen sich stattdessen in einem Terminalfenster.'},
    '{title} (ended)': {
        'en': '{title} (ended)',
        'de': '{title} (beendet)'},
    'Close terminal': {
        'en': 'Close terminal',
        'de': 'Terminal schließen'},
    'The command in this tab still runs. End it?': {
        'en': 'The command in this tab still runs. End it?',
        'de': 'Der Befehl in diesem Tab läuft noch. Beenden?'},
    'Workspace': {
        'en': 'Workspace',
        'de': 'Arbeitsordner'},
    'Network': {
        'en': 'Network',
        'de': 'Netzwerk'},
    'Proxy & privacy': {
        'en': 'Proxy & privacy',
        'de': 'Proxy & Datenschutz'},
    'Git': {
        'en': 'Git',
        'de': 'Git'},
    'Login': {
        'en': 'Login',
        'de': 'Anmeldung'},
    'column|Login': {
        'en': 'column|Login',
        'de': 'Benutzername'},
    'Display & terminal': {
        'en': 'Display & terminal',
        'de': 'Anzeige & Terminal'},
    'Hardware': {
        'en': 'Hardware',
        'de': 'Hardware'},
    'Limits': {
        'en': 'Limits',
        'de': 'Hardware-Limits'},
    'Engine': {
        'en': 'Engine',
        'de': 'Engine'},
    'More': {
        'en': 'More',
        'de': 'Weitere'},
    'Attach': {
        'en': 'Attach',
        'de': 'Verbinden'},
    'Attach in the app': {
        'en': 'Attach in the app',
        'de': 'In der App verbinden'},
    'Shell': {
        'en': 'Shell',
        'de': 'Shell'},
    "Open a shell of yours in the selected running start, in a terminal tab: under exactly the agent's rules (its network, proxy, mounts and limits), noted in its activity ({command})": {
        'en': "Open a shell of yours in the selected running start, in a terminal tab: under exactly the agent's rules (its network, proxy, mounts and limits), noted in its activity ({command})",
        'de': 'Eine eigene Shell im ausgewählten laufenden Start öffnen, in einem Terminal-Tab: unter genau den Regeln des Agenten (sein Netz, Proxy, Mounts und Limits), in seiner Aktivität vermerkt ({command})'},
    'shell: {name}': {
        'en': 'shell: {name}',
        'de': 'Shell: {name}'},
    'No shell opened': {
        'en': 'No shell opened',
        'de': 'Keine Shell geöffnet'},
    'The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).': {
        'en': 'The sandbox-ai on {host} is {version}: sandbox-ai shell needs 0.1.97 or later. Update it first (Hosts › Update sandbox-ai, or sandbox-ai hosts update {host}).',
        'de': 'Das sandbox-ai auf {host} ist {version}: sandbox-ai shell braucht 0.1.97 oder neuer. Aktualisieren Sie es zuerst (Hosts › sandbox-ai aktualisieren, oder sandbox-ai hosts update {host}).'},
    'Pause': {
        'en': 'Pause',
        'de': 'Pausieren'},
    'Resume': {
        'en': 'Resume',
        'de': 'Fortsetzen'},
    'Stop': {
        'en': 'Stop',
        'de': 'Stoppen'},
    'Delete': {
        'en': 'Delete',
        'de': 'Löschen'},
    'Start': {
        'en': 'Start',
        'de': 'Start'},
    'row|Start': {
        'en': 'row|Start',
        'de': 'Start'},
    'Approvals': {
        'en': 'Approvals',
        'de': 'Freigaben'},
    'Connections': {
        'en': 'Connections',
        'de': 'Verbindungen'},
    'Statistics': {
        'en': 'Statistics',
        'de': 'Statistik'},
    'MCP servers': {
        'en': 'MCP servers',
        'de': 'MCP-Server'},
    'Credentials': {
        'en': 'Credentials',
        'de': 'Zugangsdaten'},
    'Terminals': {
        'en': 'Terminals',
        'de': 'Terminals'},
    'System': {
        'en': 'System',
        'de': 'System'},
    'Choose a folder': {
        'en': 'Choose a folder',
        'de': 'Ordner wählen'},
    'Load': {
        'en': 'Load',
        'de': 'Laden'},
    'Save as profile…': {
        'en': 'Save as profile…',
        'de': 'Als Profil speichern…'},
    'Open project folder…': {
        'en': 'Open project folder…',
        'de': 'Projektordner öffnen…'},
    "Review a folder's .sandbox-ai.json, trust it if you agree, and start in that folder": {
        'en': "Review a folder's .sandbox-ai.json, trust it if you agree, and start in that folder",
        'de': 'Die .sandbox-ai.json eines Ordners prüfen, ihr bei Zustimmung vertrauen und in diesem Ordner starten'},
    'arguments for the agent itself, e.g. --model sonnet': {
        'en': 'arguments for the agent itself, e.g. --model sonnet',
        'de': 'Argumente für den Agenten selbst, z. B. --model sonnet'},
    'Dry run': {
        'en': 'Dry run',
        'de': 'Probelauf'},
    'Check the options and show the plan; nothing is started': {
        'en': 'Check the options and show the plan; nothing is started',
        'de': 'Optionen prüfen und den Plan zeigen; nichts wird gestartet'},
    'session name': {
        'en': 'session name',
        'de': 'Sitzungsname'},
    'empty: a codename like brisk-otter-lantern': {
        'en': 'empty: a codename like brisk-otter-lantern',
        'de': 'leer: ein Codename wie brisk-otter-lantern'},
    'Save as project configuration…': {
        'en': 'Save as project configuration…',
        'de': 'Als Projektkonfiguration speichern…'},
    'Write .sandbox-ai.json into the first workspace and trust it': {
        'en': 'Write .sandbox-ai.json into the first workspace and trust it',
        'de': '.sandbox-ai.json in den ersten Arbeitsordner schreiben und ihr vertrauen'},
    'Save profile': {
        'en': 'Save profile',
        'de': 'Profil speichern'},
    'Name of the profile:': {
        'en': 'Name of the profile:',
        'de': 'Name des Profils:'},
    'Project folder with .sandbox-ai.json': {
        'en': 'Project folder with .sandbox-ai.json',
        'de': 'Projektordner mit .sandbox-ai.json'},
    'Plan (dry run)': {
        'en': 'Plan (dry run)',
        'de': 'Plan (Probelauf)'},
    'Write and trust': {
        'en': 'Write and trust',
        'de': 'Schreiben und vertrauen'},
    'Host names (TCP/443)': {
        'en': 'Host names (TCP/443)',
        'de': 'Hostnamen (TCP/443)'},
    'IP:PORT (TCP)': {
        'en': 'IP:PORT (TCP)',
        'de': 'IP:PORT (TCP)'},
    'Sessions': {
        'en': 'Sessions',
        'de': 'Sitzungen'},
    'Allow for {run}': {
        'en': 'Allow for {run}',
        'de': 'Erlauben für {run}'},
    'Revoke for {run}': {
        'en': 'Revoke for {run}',
        'de': 'Zurücknehmen für {run}'},
    'filter (host, URL, event)': {
        'en': 'filter (host, URL, event)',
        'de': 'Filter (Host, URL, Ereignis)'},
    'only refused and errors': {
        'en': 'only refused and errors',
        'de': 'nur Abgelehntes und Fehler'},
    'follow': {
        'en': 'follow',
        'de': 'mitverfolgen'},
    'Add {name}': {
        'en': 'Add {name}',
        'de': '{name} hinzufügen'},
    'Name for --mcp': {
        'en': 'Name for --mcp',
        'de': 'Name für --mcp'},
    'Memory': {
        'en': 'Memory',
        'de': 'Speicher'},
    'Processes': {
        'en': 'Processes',
        'de': 'Prozesse'},
    'Your MCP servers (use them with --mcp NAME)': {
        'en': 'Your MCP servers (use them with --mcp NAME)',
        'de': 'Ihre MCP-Server (verwenden Sie sie mit --mcp NAME)'},
    'Catalogs: sandbox-ai-mcp (mcp:) and axross-mcp-hub (hub:)': {
        'en': 'Catalogs: sandbox-ai-mcp (mcp:) and axross-mcp-hub (hub:)',
        'de': 'Kataloge: sandbox-ai-mcp (mcp:) und axross-mcp-hub (hub:)'},
    'Add…': {
        'en': 'Add…',
        'de': 'Hinzufügen…'},
    'sandbox-ai': {
        'en': 'sandbox-ai',
        'de': 'sandbox-ai'},
    'Version {version}, from {path}': {
        'en': 'Version {version}, from {path}',
        'de': 'Version {version}, aus {path}'},
    'Update check not run yet.': {
        'en': 'Update check not run yet.',
        'de': 'Noch nicht auf Updates geprüft.'},
    'A check for updates is still running; its result follows here.': {
        'en': 'A check for updates is still running; its result follows here.',
        'de': 'Eine Suche nach Updates läuft noch; ihr Ergebnis folgt hier.'},
    'In {agent}: {words}': {
        'en': 'In {agent}: {words}',
        'de': 'In {agent}: {words}'},
    'Check for updates': {
        'en': 'Check for updates',
        'de': 'Auf Updates prüfen'},
    'Host check (sandbox-ai doctor)': {
        'en': 'Host check (sandbox-ai doctor)',
        'de': 'Host-Prüfung (sandbox-ai doctor)'},
    'Check': {
        'en': 'Check',
        'de': 'Prüfen'},
    'column|Check': {
        'en': 'column|Check',
        'de': 'Prüfung'},
    'Images, updates, privacy': {
        'en': 'Images, updates, privacy',
        'de': 'Images, Updates, Datenschutz'},
    'Privacy check of a repository…': {
        'en': 'Privacy check of a repository…',
        'de': 'Datenschutzprüfung eines Repositorys…'},
    'Settings of the app': {
        'en': 'Settings of the app',
        'de': 'Einstellungen der App'},
    'Theme': {
        'en': 'Theme',
        'de': 'Farbschema'},
    'Language': {
        'en': 'Language',
        'de': 'Sprache'},
    'Commands such as builds and logins run': {
        'en': 'Commands such as builds and logins run',
        'de': 'Befehle wie Builds und Anmeldungen laufen'},
    'The language changes when the app is started again.': {
        'en': 'The language changes when the app is started again.',
        'de': 'Die Sprache ändert sich beim nächsten Start der App.'},
    'sandbox-ai {version} from {path}': {
        'en': 'sandbox-ai {version} from {path}',
        'de': 'sandbox-ai {version} aus {path}'},
    'sandbox-ai {available} is available (installed: {installed}); update with: sandbox-ai update': {
        'en': 'sandbox-ai {available} is available (installed: {installed}); update with: sandbox-ai update',
        'de': 'sandbox-ai {available} ist verfügbar (installiert: {installed}); aktualisieren mit: sandbox-ai update'},
    'sandbox-ai {installed} is up to date.': {
        'en': 'sandbox-ai {installed} is up to date.',
        'de': 'sandbox-ai {installed} ist aktuell.'},
    'Add a folder': {
        'en': 'Add a folder',
        'de': 'Einen Ordner hinzufügen'},
    'Profile': {
        'en': 'Profile',
        'de': 'Profil'},
    'Agent arguments': {
        'en': 'Agent arguments',
        'de': 'Agent-Argumente'},
    'Options not shown': {
        'en': 'Options not shown',
        'de': 'Nicht angezeigte Optionen'},
    'The launcher refused these options': {
        'en': 'The launcher refused these options',
        'de': 'Der Launcher hat diese Optionen abgelehnt'},
    'Session': {
        'en': 'Session',
        'de': 'Sitzung'},
    'Give the session a name first.': {
        'en': 'Give the session a name first.',
        'de': 'Geben Sie der Sitzung zuerst einen Namen.'},
    'Project configuration': {
        'en': 'Project configuration',
        'de': 'Projektkonfiguration'},
    'Choose a workspace first: the file is written there.': {
        'en': 'Choose a workspace first: the file is written there.',
        'de': 'Wählen Sie zuerst einen Arbeitsordner: Die Datei wird dort geschrieben.'},
    'Written and trusted: {path}': {
        'en': 'Written and trusted: {path}',
        'de': 'Geschrieben und vertraut: {path}'},
    'Proxy': {
        'en': 'Proxy',
        'de': 'Proxy'},
    'Allow…': {
        'en': 'Allow…',
        'de': 'Erlauben…'},
    'Revoke…': {
        'en': 'Revoke…',
        'de': 'Zurücknehmen…'},
    'The sandbox may no longer reach it (a connection open to it now ends too). A name takes all its addresses back; a group, everything in it shown.': {
        'en': 'The sandbox may no longer reach it (a connection open to it now ends too). A name takes all its addresses back; a group, everything in it shown.',
        'de': 'Die Sandbox darf es nicht mehr erreichen (eine jetzt dorthin offene Verbindung endet ebenfalls). Ein Name nimmt alle seine Adressen zurück, eine Gruppe alles darin Angezeigte.'},
    'Allow everything…': {
        'en': 'Allow everything…',
        'de': 'Alles erlauben…'},
    'Allow everything': {
        'en': 'Allow everything',
        'de': 'Alles erlauben'},
    "Open the sandbox's network to every address for this run (sandbox-ai net allow --allow-net 0.0.0.0/0 --allow-net ::/0 --dns)": {
        'en': "Open the sandbox's network to every address for this run (sandbox-ai net allow --allow-net 0.0.0.0/0 --allow-net ::/0 --dns)",
        'de': 'Das Netz der Sandbox für diesen Lauf zu jeder Adresse öffnen (sandbox-ai net allow --allow-net 0.0.0.0/0 --allow-net ::/0 --dns)'},
    'Unfold all': {
        'en': 'Unfold all',
        'de': 'Alle aufklappen'},
    'Show the addresses of every name': {
        'en': 'Show the addresses of every name',
        'de': 'Die Adressen jedes Namens zeigen'},
    'Fold all': {
        'en': 'Fold all',
        'de': 'Alle zuklappen'},
    'Show the names and groups only': {
        'en': 'Show the names and groups only',
        'de': 'Nur die Namen und Gruppen zeigen'},
    'Filter what it may reach': {
        'en': 'Filter what it may reach',
        'de': 'Filtern, was sie erreichen darf'},
    'Filter: a name, an address or a port': {
        'en': 'Filter: a name, an address or a port',
        'de': 'Filter: ein Name, eine Adresse oder ein Port'},
    'Show only what holds this text: in a name, an address or a port': {
        'en': 'Show only what holds this text: in a name, an address or a port',
        'de': 'Nur zeigen, was diesen Text enthält: in einem Namen, einer Adresse oder einem Port'},
    'Addresses or names': {
        'en': 'Addresses or names',
        'de': 'Adressen oder Namen'},
    'Everything it may reach now, grouped by source: this run (Allow…, an answer) or its start (provider, options, project file, kept approvals). Unfold a name to see its addresses. Revoke takes back what this run added; Keep for later starts writes it into the project file.': {
        'en': 'Everything it may reach now, grouped by source: this run (Allow…, an answer) or its start (provider, options, project file, kept approvals). Unfold a name to see its addresses. Revoke takes back what this run added; Keep for later starts writes it into the project file.',
        'de': 'Alles, was sie jetzt erreichen darf, nach Herkunft gruppiert: dieser Lauf (Erlauben…, eine Antwort) oder sein Start (Anbieter, Optionen, Projektdatei, gespeicherte Freigaben). Ein Name aufgeklappt zeigt seine Adressen. Zurücknehmen nimmt zurück, was dieser Lauf hinzufügte; Für spätere Starts behalten schreibt es in die Projektdatei.'},
    'names: {count}': {
        'en': 'names: {count}',
        'de': 'Namen: {count}'},
    'addresses: {count}': {
        'en': 'addresses: {count}',
        'de': 'Adressen: {count}'},
    'address': {
        'en': 'address',
        'de': 'Adresse'},
    'Allowed during this run': {
        'en': 'Allowed during this run',
        'de': 'In diesem Lauf erlaubt'},
    'Released from a question during this run': {
        'en': 'Released from a question during this run',
        'de': 'In diesem Lauf aus einer Frage freigegeben'},
    'Passed by name (not released by you)': {
        'en': 'Passed by name (not released by you)',
        'de': 'Durch Namen durchgelassen (nicht von Ihnen freigegeben)'},
    'At its start: {source}': {
        'en': 'At its start: {source}',
        'de': 'Bei ihrem Start: {source}'},
    '{title} ({count})': {
        'en': '{title} ({count})',
        'de': '{title} ({count})'},
    '{title} ({shown} of {count})': {
        'en': '{title} ({shown} of {count})',
        'de': '{title} ({shown} von {count})'},
    'The security mode {mode} of this sandbox refuses it: a running sandbox opens nothing its mode refuses. Answer its questions instead (Blocked), or start it again with a laxer mode.': {
        'en': 'The security mode {mode} of this sandbox refuses it: a running sandbox opens nothing its mode refuses. Answer its questions instead (Blocked), or start it again with a laxer mode.',
        'de': 'Der Sicherheitsmodus {mode} dieser Sandbox lehnt es ab: Eine laufende Sandbox öffnet nichts, was ihr Modus ablehnt. Beantworten Sie stattdessen ihre Fragen (Gesperrt) oder starten Sie sie mit einem lockereren Modus neu.'},
    'It may reach every address already (Revoke takes it back).': {
        'en': 'It may reach every address already (Revoke takes it back).',
        'de': 'Sie darf schon jede Adresse erreichen (Zurücknehmen nimmt es zurück).'},
    'Allow everything: {run}': {
        'en': 'Allow everything: {run}',
        'de': 'Alles erlauben: {run}'},
    'Let {run} reach every address for this run? The agent then connects to every server on the internet and - unless the run excludes it - to your local network, and its DNS lookups go to any name.\n\nWhat still holds: the connection proxy (its rules and its log), the approvals for publishing, the privacy check of pushes and the kill switch.\n\nRevoke takes it back (the networks 0.0.0.0/0 and ::/0 are rows of this list then).': {
        'en': 'Let {run} reach every address for this run? The agent then connects to every server on the internet and - unless the run excludes it - to your local network, and its DNS lookups go to any name.\n\nWhat still holds: the connection proxy (its rules and its log), the approvals for publishing, the privacy check of pushes and the kill switch.\n\nRevoke takes it back (the networks 0.0.0.0/0 and ::/0 are rows of this list then).',
        'de': '{run} für diesen Lauf jede Adresse erreichen lassen? Der Agent verbindet sich dann mit jedem Server im Internet und - sofern der Lauf es nicht ausschließt - mit Ihrem lokalen Netz, und seine DNS-Abfragen gehen für jeden Namen hinaus.\n\nWas weiterhin gilt: der Verbindungs-Proxy (seine Regeln und sein Protokoll), die Freigaben für das Veröffentlichen, die Datenschutzprüfung der Pushes und der Notaus.\n\nZurücknehmen nimmt es zurück (die Netze 0.0.0.0/0 und ::/0 sind dann Zeilen dieser Liste).'},
    'Allow everything for this run': {
        'en': 'Allow everything for this run',
        'de': 'Alles für diesen Lauf erlauben'},
    'Allow everything and keep it for later starts': {
        'en': 'Allow everything and keep it for later starts',
        'de': 'Alles erlauben und für spätere Starts behalten'},
    'Connection log': {
        'en': 'Connection log',
        'de': 'Verbindungsprotokoll'},
    'Backend': {
        'en': 'Backend',
        'de': 'Backend'},
    'Status': {
        'en': 'Status',
        'de': 'Status'},
    'Select a running sandbox first.': {
        'en': 'Select a running sandbox first.',
        'de': 'Wählen Sie zuerst eine laufende Sandbox.'},
    'Select a session first.': {
        'en': 'Select a session first.',
        'de': 'Wählen Sie zuerst eine Sitzung.'},
    'session {name}': {
        'en': 'session {name}',
        'de': 'Sitzung {name}'},
}
