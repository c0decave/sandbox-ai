"""English and German texts of the app, part 2 of 13 (i18n.TEXTS: every entry has both). the LLM traffic page (traffic_page.py): what an agent and its model exchanged...

See texts/__init__.py: the parts are merged in order; a key may be in one part only."""

TEXTS = {
    # == the LLM traffic page (traffic_page.py): what an agent and its model exchanged ==
    'With the LLM traffic (each model request, never the conversation)': {
        'en': 'With the LLM traffic (each model request, never the conversation)',
        'de': 'Mit dem LLM-Verkehr (jede Modellanfrage, nie das Gespräch)'},
    "A section on the LLM traffic log: every model request's model, status, time, tokens and what the loop guard did (sandbox-ai report --llm-traffic)": {
        'en': "A section on the LLM traffic log: every model request's model, status, time, tokens and what the loop guard did (sandbox-ai report --llm-traffic)",
        'de': 'Ein Abschnitt über das LLM-Verkehrsprotokoll: Modell, Status, Zeit, Tokens jeder Modellanfrage und was der Schleifenschutz tat (sandbox-ai report --llm-traffic)'},
    'LLM traffic': {
        'en': 'LLM traffic',
        'de': 'LLM-Verkehr'},
    'What an agent and its model exchanged, request by request: the messages, tool calls and results, the answer, and what the relay changed.': {
        'en': 'What an agent and its model exchanged, request by request: the messages, tool calls and results, the answer, and what the relay changed.',
        'de': 'Was ein Agent und sein Modell austauschten, Anfrage für Anfrage: die Nachrichten, Werkzeugaufrufe und Ergebnisse, die Antwort und was das Relay änderte.'},
    'Pick a run with --llm and read its last request as a chat.': {
        'en': 'Pick a run with --llm and read its last request as a chat.',
        'de': 'Wählen Sie einen Lauf mit --llm und lesen Sie seine letzte Anfrage als Chat.'},
    '#': {
        'en': '#',
        'de': '#'},
    'Tokens in/out': {
        'en': 'Tokens in/out',
        'de': 'Tokens ein/aus'},
    'Time taken': {
        'en': 'Time taken',
        'de': 'Dauer'},
    'column|New': {
        'en': 'column|New',
        'de': 'Neu'},
    'Not set by the agent; set by {why}': {
        'en': 'Not set by the agent; set by {why}',
        'de': 'Vom Agenten nicht gesetzt; gesetzt durch {why}'},
    '{role} (reasoning)': {
        'en': '{role} (reasoning)',
        'de': '{role} (Reasoning)'},
    'The loop guard added a note to {where}': {
        'en': 'The loop guard added a note to {where}',
        'de': 'Der Schleifenschutz fügte {where} eine Notiz hinzu'},
    'Was {old}; changed by {why}': {
        'en': 'Was {old}; changed by {why}',
        'de': 'War {old}; geändert durch {why}'},
    '{count} requests': {
        'en': '{count} requests',
        'de': '{count} Anfragen'},
    'truncated': {
        'en': 'truncated',
        'de': 'gekürzt'},
    '{role} → tool call {name}': {
        'en': '{role} → tool call {name}',
        'de': '{role} → Werkzeugaufruf {name}'},
    'Chat': {
        'en': 'Chat',
        'de': 'Chat'},
    'Run or session': {
        'en': 'Run or session',
        'de': 'Lauf oder Sitzung'},
    'search the run (messages, tools, answers)': {
        'en': 'search the run (messages, tools, answers)',
        'de': 'den Lauf durchsuchen (Nachrichten, Werkzeuge, Antworten)'},
    'Search': {
        'en': 'Search',
        'de': 'Suchen'},
    'New requests appear as the agent sends them': {
        'en': 'New requests appear as the agent sends them',
        'de': 'Neue Anfragen erscheinen, sobald der Agent sie sendet'},
    'Request': {
        'en': 'Request',
        'de': 'Anfrage'},
    'New in this request': {
        'en': 'New in this request',
        'de': 'Neu in dieser Anfrage'},
    'Only the messages this request added to the conversation (what is new since the request it continues); off: the whole conversation as it went to the model': {
        'en': 'Only the messages this request added to the conversation (what is new since the request it continues); off: the whole conversation as it went to the model',
        'de': 'Nur die Nachrichten, die diese Anfrage dem Gespräch hinzufügte (was seit der Anfrage, die sie fortsetzt, neu ist); aus: das ganze Gespräch, wie es an das Modell ging'},
    'Open in a window': {
        'en': 'Open in a window',
        'de': 'In einem Fenster öffnen'},
    'Choose a request to see what went to the model and what came back.': {
        'en': 'Choose a request to see what went to the model and what came back.',
        'de': 'Wählen Sie eine Anfrage, um zu sehen, was an das Modell ging und was zurückkam.'},
    'Raw JSON': {
        'en': 'Raw JSON',
        'de': 'Roh-JSON'},
    '{count} requests contain {text}': {
        'en': '{count} requests contain {text}',
        'de': '{count} Anfragen enthalten {text}'},
    'Request #{n} · {model} · {time}': {
        'en': 'Request #{n} · {model} · {time}',
        'de': 'Anfrage #{n} · {model} · {time}'},
    'Request #{n} · {model}': {
        'en': 'Request #{n} · {model}',
        'de': 'Anfrage #{n} · {model}'},
    'Choose a request': {
        'en': 'Choose a request',
        'de': 'Wählen Sie eine Anfrage'},
    'No request to export': {
        'en': 'No request to export',
        'de': 'Keine Anfrage zum Exportieren'},
    'Export the LLM traffic': {
        'en': 'Export the LLM traffic',
        'de': 'Den LLM-Verkehr exportieren'},
    'Exporting…': {
        'en': 'Exporting…',
        'de': 'Wird exportiert…'},
    'Exported to {path}': {
        'en': 'Exported to {path}',
        'de': 'Exportiert nach {path}'},
    'tool result': {
        'en': 'tool result',
        'de': 'Werkzeugergebnis'},
    '(removed)': {
        'en': '(removed)',
        'de': '(entfernt)'},
    "the server's or the start's parameter": {
        'en': "the server's or the start's parameter",
        'de': 'den Parameter des Servers oder des Starts'},
    'raised after a cut answer': {
        'en': 'raised after a cut answer',
        'de': 'nach einer abgeschnittenen Antwort erhöht'},
    'the loop guard': {
        'en': 'the loop guard',
        'de': 'den Schleifenschutz'},
    'Field': {
        'en': 'Field',
        'de': 'Feld'},
    'Value as sent': {
        'en': 'Value as sent',
        'de': 'Wert wie gesendet'},
    "The relay's change": {
        'en': "The relay's change",
        'de': 'Änderung des Relays'},
    'This sandbox-ai has no LLM traffic log yet; update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no LLM traffic log yet; update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat noch kein LLM-Verkehrsprotokoll; aktualisieren Sie es mit: sandbox-ai update'},
    'No LLM traffic recorded yet: it is written while a sandbox with --llm runs (or with --llm-traffic all).': {
        'en': 'No LLM traffic recorded yet: it is written while a sandbox with --llm runs (or with --llm-traffic all).',
        'de': 'Noch kein LLM-Verkehr aufgezeichnet: Er wird geschrieben, während eine Sandbox mit --llm läuft (oder mit --llm-traffic all).'},
    '(cut here: Export… holds all of it)': {
        'en': '(cut here: Export… holds all of it)',
        'de': '(hier gekürzt: Exportieren… enthält alles)'},
    'Choose a request first.': {
        'en': 'Choose a request first.',
        'de': 'Wählen Sie zuerst eine Anfrage.'},
    'Markdown (*.md)': {
        'en': 'Markdown (*.md)',
        'de': 'Markdown (*.md)'},
    'Not exported: {error}': {
        'en': 'Not exported: {error}',
        'de': 'Nicht exportiert: {error}'},
    'Tool calls: {names}': {
        'en': 'Tool calls: {names}',
        'de': 'Werkzeugaufrufe: {names}'},
    'Run: {run} · {state} ({folder})': {
        'en': 'Run: {run} · {state} ({folder})',
        'de': 'Lauf: {run} · {state} ({folder})'},
    'earlier': {
        'en': 'earlier',
        'de': 'früher'},
    'the relay added a note': {
        'en': 'the relay added a note',
        'de': 'das Relay fügte eine Notiz hinzu'},
    'Show all ({count} characters)': {
        'en': 'Show all ({count} characters)',
        'de': 'Alles zeigen ({count} Zeichen)'},
    'New in this request: {new} of {total} messages': {
        'en': 'New in this request: {new} of {total} messages',
        'de': 'Neu in dieser Anfrage: {new} von {total} Nachrichten'},
    'No answer recorded.': {
        'en': 'No answer recorded.',
        'de': 'Keine Antwort aufgezeichnet.'},
    'This request as Markdown…': {
        'en': 'This request as Markdown…',
        'de': 'Diese Anfrage als Markdown…'},
    'This request as JSON…': {
        'en': 'This request as JSON…',
        'de': 'Diese Anfrage als JSON…'},
    'The whole run as Markdown…': {
        'en': 'The whole run as Markdown…',
        'de': 'Den ganzen Lauf als Markdown…'},
    'The whole run as JSON lines…': {
        'en': 'The whole run as JSON lines…',
        'de': 'Den ganzen Lauf als JSON-Zeilen…'},
    # == presets: sandbox-ai's categories in the gallery, a board saved as a preset of yours ==
    'sandbox-ai: {category}': {
        'en': 'sandbox-ai: {category}',
        'de': 'sandbox-ai: {category}'},
    'sandbox-ai on {host}: {category}': {
        'en': 'sandbox-ai on {host}: {category}',
        'de': 'sandbox-ai auf {host}: {category}'},
    'Folder mounted at {target}': {
        'en': 'Folder mounted at {target}',
        'de': 'Ordner, eingebunden unter {target}'},
    'Folder of the MCP server {name} ({target})': {
        'en': 'Folder of the MCP server {name} ({target})',
        'de': 'Ordner des MCP-Servers {name} ({target})'},
    'This preset holds paths of this computer ({paths}): at its next use each is offered as the default, to change for another project or computer.': {
        'en': 'This preset holds paths of this computer ({paths}): at its next use each is offered as the default, to change for another project or computer.',
        'de': 'Diese Vorlage enthält Pfade dieses Rechners ({paths}): Bei der nächsten Verwendung wird jeder als Standard angeboten, zu ändern für ein anderes Projekt oder einen anderen Rechner.'},
    'Devices of this computer: {devices}.': {
        'en': 'Devices of this computer: {devices}.',
        'de': 'Geräte dieses Rechners: {devices}.'},
    'Registered on this computer by name (another one needs them too): {names}.': {
        'en': 'Registered on this computer by name (another one needs them too): {names}.',
        'de': 'Auf diesem Rechner mit Namen registriert (ein anderer braucht sie auch): {names}.'},
    'Change the preset': {
        'en': 'Change the preset',
        'de': 'Vorlage ändern'},
    'What it is for, what it opens and what it needs (several lines)': {
        'en': 'What it is for, what it opens and what it needs (several lines)',
        'de': 'Wofür sie ist, was sie öffnet und was sie braucht (mehrere Zeilen)'},
    'Notes, one per line (shown with the preset)': {
        'en': 'Notes, one per line (shown with the preset)',
        'de': 'Hinweise, einer je Zeile (mit der Vorlage angezeigt)'},
    'Keep the folders (workspaces, mounts) and the values filled in': {
        'en': 'Keep the folders (workspaces, mounts) and the values filled in',
        'de': 'Ordner (Arbeitsordner, Einbindungen) und ausgefüllte Werte behalten'},
    'Kept: at the next use each folder is offered with its path of now, to change. Not kept: no workspaces, every folder asked for anew. Secrets are never kept.': {
        'en': 'Kept: at the next use each folder is offered with its path of now, to change. Not kept: no workspaces, every folder asked for anew. Secrets are never kept.',
        'de': 'Behalten: Bei der nächsten Verwendung wird jeder Ordner mit seinem jetzigen Pfad angeboten, zum Ändern. Nicht behalten: keine Arbeitsordner, jeder Ordner wird neu erfragt. Geheimnisse werden nie behalten.'},
    'Replace my preset “{name}” (the board came from it)': {
        'en': 'Replace my preset “{name}” (the board came from it)',
        'de': 'Meine Vorlage „{name}“ ersetzen (das Board stammt von ihr)'},
    'Notes': {
        'en': 'Notes',
        'de': 'Hinweise'},
    'Secrets are never kept: a board with one is not saved. Paths of this computer are named in a note of the preset.': {
        'en': 'Secrets are never kept: a board with one is not saved. Paths of this computer are named in a note of the preset.',
        'de': 'Geheimnisse werden nie behalten: Ein Board mit einem wird nicht gespeichert. Pfade dieses Rechners nennt ein Hinweis der Vorlage.'},
    'Replace the preset': {
        'en': 'Replace the preset',
        'de': 'Vorlage ersetzen'},
    'Replace your preset {name} with the board shown now?': {
        'en': 'Replace your preset {name} with the board shown now?',
        'de': 'Ihre Vorlage {name} durch das jetzt gezeigte Board ersetzen?'},
    'Keep the board shown now as a preset of your own, with its values and folders if you like (never a secret)': {
        'en': 'Keep the board shown now as a preset of your own, with its values and folders if you like (never a secret)',
        'de': 'Das jetzt gezeigte Board als eigene Vorlage behalten, auf Wunsch mit seinen Werten und Ordnern (nie ein Geheimnis)'},
    'Change the name, description, category and notes of your preset': {
        'en': 'Change the name, description, category and notes of your preset',
        'de': 'Name, Beschreibung, Kategorie und Hinweise Ihrer Vorlage ändern'},
    'Keep this board where it belongs (Ctrl+S): in the preset of yours it was made from, else in its project\'s file, else as a new preset of yours': {
        'en': 'Keep this board where it belongs (Ctrl+S): in the preset of yours it was made from, else in its project\'s file, else as a new preset of yours',
        'de': 'Dieses Board dort speichern, wo es hingehört (Strg+S): in Ihrer Vorlage, aus der es entstand, sonst in der Datei seines Projekts, sonst als neue Vorlage von Ihnen'},
    'Save the board': {
        'en': 'Save the board',
        'de': 'Board speichern'},
    'Saved into your preset {name}.': {
        'en': 'Saved into your preset {name}.',
        'de': 'In Ihre Vorlage {name} gespeichert.'},
    'Save as preset…': {
        'en': 'Save as preset…',
        'de': 'Als Vorlage speichern…'},
    'Keep this board as a preset of your own, with its values, folders, notes and layout (never a secret); a board made from one of yours can replace it': {
        'en': 'Keep this board as a preset of your own, with its values, folders, notes and layout (never a secret); a board made from one of yours can replace it',
        'de': 'Dieses Board als eigene Vorlage behalten, mit seinen Werten, Ordnern, Hinweisen und seiner Anordnung (nie ein Geheimnis); ein Board aus einer Ihrer Vorlagen kann diese ersetzen'},
    'Saved as your preset {name}: New from preset… lists it under My presets.': {
        'en': 'Saved as your preset {name}: New from preset… lists it under My presets.',
        'de': 'Als Ihre Vorlage {name} gespeichert: Neu aus Vorlage… zeigt sie unter Meine Vorlagen.'},
    # == your own images and services (images_page.py: Your images; board: the Service part) ==
    "Services need the Podman backend: they are containers in the sandbox's pod.": {
        'en': "Services need the Podman backend: they are containers in the sandbox's pod.",
        'de': 'Services brauchen das Podman-Backend: Sie sind Container im Pod der Sandbox.'},
    "Services run on this machine's Podman, where your images are pinned: not with --podman-url.": {
        'en': "Services run on this machine's Podman, where your images are pinned: not with --podman-url.",
        'de': 'Services laufen im Podman dieses Rechners, wo Ihre Images gepinnt sind: nicht mit --podman-url.'},
    "Service {name}: the image {image} is UNCHECKED (nobody reviewed it); it runs beside the agent, behind the sandbox's firewall and proxy": {
        'en': "Service {name}: the image {image} is UNCHECKED (nobody reviewed it); it runs beside the agent, behind the sandbox's firewall and proxy",
        'de': 'Service {name}: Das Image {image} ist UNCHECKED (niemand hat es geprüft); es läuft neben dem Agenten, hinter Firewall und Proxy der Sandbox'},
    'Service (container)': {
        'en': 'Service (container)',
        'de': 'Service (Container)'},
    'The service {name} cannot be read: {error}': {
        'en': 'The service {name} cannot be read: {error}',
        'de': 'Der Service {name} lässt sich nicht lesen: {error}'},
    "A service's name is lower-case letters, digits and '-' (up to 24).": {
        'en': "A service's name is lower-case letters, digits and '-' (up to 24).",
        'de': "Der Name eines Service besteht aus Kleinbuchstaben, Ziffern und '-' (bis zu 24)."},
    'Choose the image of the service {name}: one of your images (Images page, Your images).': {
        'en': 'Choose the image of the service {name}: one of your images (Images page, Your images).',
        'de': 'Wählen Sie das Image des Service {name}: eines Ihrer Images (Seite Images, Eigene Images).'},
    'Two services are named {name}.': {
        'en': 'Two services are named {name}.',
        'de': 'Zwei Services heißen {name}.'},
    "Image variant {name} is built on your image {base}, UNCHECKED: the sandbox's own firewall, proxy and approvals run from that image's programs": {
        'en': "Image variant {name} is built on your image {base}, UNCHECKED: the sandbox's own firewall, proxy and approvals run from that image's programs",
        'de': 'Die Image-Variante {name} ist auf Ihrem Image {base} gebaut, UNCHECKED: Firewall, Proxy und Rückfragen der Sandbox laufen mit den Programmen dieses Images'},
    'Service {name}: a writable root file system': {
        'en': 'Service {name}: a writable root file system',
        'de': 'Service {name}: ein beschreibbares Root-Dateisystem'},
    'Secret {secret} given to the service {name}': {
        'en': 'Secret {secret} given to the service {name}',
        'de': 'Geheimnis {secret} an den Service {name} gegeben'},
    "A container of one of your images (a database, a cache, a search engine, a test target) beside the agent, in the sandbox's pod: reached at localhost:PORT, behind the same firewall and proxy. Its image is unchecked: nobody reviewed it": {
        'en': "A container of one of your images (a database, a cache, a search engine, a test target) beside the agent, in the sandbox's pod: reached at localhost:PORT, behind the same firewall and proxy. Its image is unchecked: nobody reviewed it",
        'de': 'Ein Container eines Ihrer Images (eine Datenbank, ein Cache, eine Suchmaschine, ein Testziel) neben dem Agenten, im Pod der Sandbox: erreichbar unter localhost:PORT, hinter derselben Firewall und demselben Proxy. Sein Image ist ungeprüft: niemand hat es geprüft'},
    'Port {port} is taken by the service {name} already.': {
        'en': 'Port {port} is taken by the service {name} already.',
        'de': 'Port {port} ist schon vom Service {name} belegt.'},
    'this sandbox-ai has no services (sandbox-ai update)': {
        'en': 'this sandbox-ai has no services (sandbox-ai update)',
        'de': 'dieses sandbox-ai kennt keine Services (sandbox-ai update)'},
    "UNCHECKED: the image of a service has been reviewed by nobody. The service runs beside the agent, in the sandbox's pod, behind the same firewall and connection proxy; the agent reaches it at localhost:PORT. Treat what it returns as untrusted.": {
        'en': "UNCHECKED: the image of a service has been reviewed by nobody. The service runs beside the agent, in the sandbox's pod, behind the same firewall and connection proxy; the agent reaches it at localhost:PORT. Treat what it returns as untrusted.",
        'de': 'UNCHECKED: Das Image eines Service hat niemand geprüft. Der Service läuft neben dem Agenten, im Pod der Sandbox, hinter derselben Firewall und demselben Verbindungs-Proxy; der Agent erreicht ihn unter localhost:PORT. Behandeln Sie, was er liefert, als nicht vertrauenswürdig.'},
    'e.g. db or cache': {
        'en': 'e.g. db or cache',
        'de': 'z. B. db oder cache'},
    'Add one of your images: from a registry (pulled once, pinned by digest) or your own Containerfile': {
        'en': 'Add one of your images: from a registry (pulled once, pinned by digest) or your own Containerfile',
        'de': 'Eines Ihrer Images hinzufügen: aus einer Registry (einmal geholt, per Digest gepinnt) oder aus Ihrem eigenen Containerfile'},
    'Add from a registry…': {
        'en': 'Add from a registry…',
        'de': 'Aus einer Registry hinzufügen…'},
    'Add from a Containerfile…': {
        'en': 'Add from a Containerfile…',
        'de': 'Aus einem Containerfile hinzufügen…'},
    'e.g. 5432 (the agent reaches it at localhost:5432)': {
        'en': 'e.g. 5432 (the agent reaches it at localhost:5432)',
        'de': 'z. B. 5432 (der Agent erreicht ihn unter localhost:5432)'},
    'Ports': {
        'en': 'Ports',
        'de': 'Ports'},
    'the first port; none: do not wait': {
        'en': 'the first port; none: do not wait',
        'de': 'der erste Port; none: nicht warten'},
    'The agent starts once this port accepts connections': {
        'en': 'The agent starts once this port accepts connections',
        'de': 'Der Agent startet, sobald dieser Port Verbindungen annimmt'},
    'Ready when': {
        'en': 'Ready when',
        'de': 'Bereit, wenn'},
    'Wait at most (s)': {
        'en': 'Wait at most (s)',
        'de': 'Höchstens warten (s)'},
    'KEY=VALUE per line (nothing secret: it is in the project file); KEY alone passes your variable': {
        'en': 'KEY=VALUE per line (nothing secret: it is in the project file); KEY alone passes your variable',
        'de': 'KEY=WERT pro Zeile (nichts Geheimes: es steht in der Projektdatei); KEY allein reicht Ihre Variable weiter'},
    'KEY=SECRET per line: KEY gets the secret SECRET of sandbox-ai secrets (only its name is kept)': {
        'en': 'KEY=SECRET per line: KEY gets the secret SECRET of sandbox-ai secrets (only its name is kept)',
        'de': 'KEY=GEHEIMNIS pro Zeile: KEY bekommt das Geheimnis GEHEIMNIS aus sandbox-ai secrets (nur sein Name wird gespeichert)'},
    'a writable folder per line, e.g. /data': {
        'en': 'a writable folder per line, e.g. /data',
        'de': 'ein beschreibbarer Ordner pro Zeile, z. B. /data'},
    'Data folders': {
        'en': 'Data folders',
        'de': 'Datenordner'},
    'keep the data with the start (a Podman volume; else a tmpfs that goes with the run)': {
        'en': 'keep the data with the start (a Podman volume; else a tmpfs that goes with the run)',
        'de': 'Daten mit dem Start behalten (ein Podman-Volume; sonst ein tmpfs, das mit dem Lauf verschwindet)'},
    "the image's own user; UID or UID:GID": {
        'en': "the image's own user; UID or UID:GID",
        'de': 'der eigene Benutzer des Images; UID oder UID:GID'},
    'read-only root file system': {
        'en': 'read-only root file system',
        'de': 'schreibgeschütztes Root-Dateisystem'},
    'Option': {
        'en': 'Option',
        'de': 'Option'},
    'Adding the image {name}…': {
        'en': 'Adding the image {name}…',
        'de': 'Das Image {name} wird hinzugefügt…'},
    'As given': {
        'en': 'As given',
        'de': 'Wie angegeben'},
    'Pinned as': {
        'en': 'Pinned as',
        'de': 'Gepinnt als'},
    '{name} is added, pinned. It is UNCHECKED: nobody reviewed it.': {
        'en': '{name} is added, pinned. It is UNCHECKED: nobody reviewed it.',
        'de': '{name} ist hinzugefügt und gepinnt. Es ist UNCHECKED: niemand hat es geprüft.'},
    'Reading your images (sandbox-ai images list)…': {
        'en': 'Reading your images (sandbox-ai images list)…',
        'de': 'Ihre Images werden gelesen (sandbox-ai images list)…'},
    'sandbox-ai did not add the image {name}.': {
        'en': 'sandbox-ai did not add the image {name}.',
        'de': 'sandbox-ai hat das Image {name} nicht hinzugefügt.'},
    "The variant {name} is built on your image {base}, UNCHECKED: the sandbox's own supervisor (its firewall, connection proxy and approvals) runs from that image's programs. The security modes high and paranoid refuse it.": {
        'en': "The variant {name} is built on your image {base}, UNCHECKED: the sandbox's own supervisor (its firewall, connection proxy and approvals) runs from that image's programs. The security modes high and paranoid refuse it.",
        'de': 'Die Variante {name} ist auf Ihrem Image {base} gebaut, UNCHECKED: Der Supervisor der Sandbox selbst (ihre Firewall, ihr Verbindungs-Proxy und ihre Rückfragen) läuft mit den Programmen dieses Images. Die Sicherheitsmodi high und paranoid lehnen sie ab.'},
    'UNCHECKED': {
        'en': 'UNCHECKED',
        'de': 'UNCHECKED'},
    "UNCHECKED: nobody reviewed this image. It is pinned to what was pulled or built when it was added, nothing more. A service of it runs behind the sandbox's firewall and proxy like the agent; as a variant's base it runs the sandbox's own supervisor (firewall, proxy, approvals).": {
        'en': "UNCHECKED: nobody reviewed this image. It is pinned to what was pulled or built when it was added, nothing more. A service of it runs behind the sandbox's firewall and proxy like the agent; as a variant's base it runs the sandbox's own supervisor (firewall, proxy, approvals).",
        'de': 'UNCHECKED: Niemand hat dieses Image geprüft. Es ist auf das gepinnt, was beim Hinzufügen geholt oder gebaut wurde, nicht mehr. Ein Service davon läuft wie der Agent hinter Firewall und Proxy der Sandbox; als Basis einer Variante führt es den Supervisor der Sandbox selbst aus (Firewall, Proxy, Rückfragen).'},
    "the agent's own base (sandbox-ai's image)": {
        'en': "the agent's own base (sandbox-ai's image)",
        'de': 'die eigene Basis des Agenten (das Image von sandbox-ai)'},
    'Base image': {
        'en': 'Base image',
        'de': 'Basis-Image'},
    'Add an image from a registry': {
        'en': 'Add an image from a registry',
        'de': 'Ein Image aus einer Registry hinzufügen'},
    'e.g. docker.io/library/redis:7-alpine or quay.io/org/app@sha256:…': {
        'en': 'e.g. docker.io/library/redis:7-alpine or quay.io/org/app@sha256:…',
        'de': 'z. B. docker.io/library/redis:7-alpine oder quay.io/org/app@sha256:…'},
    "the repository's last part": {
        'en': "the repository's last part",
        'de': 'der letzte Teil des Repositorys'},
    'Replace an image of this name (pin it anew)': {
        'en': 'Replace an image of this name (pin it anew)',
        'de': 'Ein Image dieses Namens ersetzen (neu pinnen)'},
    'Image reference': {
        'en': 'Image reference',
        'de': 'Image-Referenz'},
    'Pull and pin': {
        'en': 'Pull and pin',
        'de': 'Holen und pinnen'},
    # == finding packages and browsing registries (package_search.py, registry_browser.py) ==
    '{count} of {total} packages of {system} ({manager}) in {image}': {
        'en': '{count} of {total} packages of {system} ({manager}) in {image}',
        'de': '{count} von {total} Paketen von {system} ({manager}) in {image}'},
    'This sandbox-ai cannot search packages yet; update it (sandbox-ai update).': {
        'en': 'This sandbox-ai cannot search packages yet; update it (sandbox-ai update).',
        'de': 'Dieses sandbox-ai kann noch keine Pakete suchen; aktualisieren Sie es (sandbox-ai update).'},
    'The search failed (exit status {status}).': {
        'en': 'The search failed (exit status {status}).',
        'de': 'Die Suche ist fehlgeschlagen (Exit-Status {status}).'},
    'Find packages': {
        'en': 'Find packages',
        'de': 'Pakete finden'},
    'Search for packages': {
        'en': 'Search for packages',
        'de': 'Nach Paketen suchen'},
    'Stop this search': {
        'en': 'Stop this search',
        'de': 'Diese Suche anhalten'},
    'Packages found': {
        'en': 'Packages found',
        'de': 'Gefundene Pakete'},
    'Add the selected packages to the list (saved with Save)': {
        'en': 'Add the selected packages to the list (saved with Save)',
        'de': 'Die gewählten Pakete der Liste hinzufügen (gespeichert mit Speichern)'},
    '{count} found on npm': {
        'en': '{count} found on npm',
        'de': '{count} auf npm gefunden'},
    '{count} found on PyPI (the exact name, then names holding the words)': {
        'en': '{count} found on PyPI (the exact name, then names holding the words)',
        'de': '{count} auf PyPI gefunden (der genaue Name, dann Namen, die die Wörter enthalten)'},
    'Add OS packages to {name}': {
        'en': 'Add OS packages to {name}',
        'de': 'OS-Pakete zu {name} hinzufügen'},
    'Name of the new image': {
        'en': 'Name of the new image',
        'de': 'Name des neuen Images'},
    'Packages to add': {
        'en': 'Packages to add',
        'de': 'Hinzuzufügende Pakete'},
    'package name': {
        'en': 'package name',
        'de': 'Paketname'},
    'Build it': {
        'en': 'Build it',
        'de': 'Bauen'},
    'Read the index again': {
        'en': 'Read the index again',
        'de': 'Index neu lesen'},
    'Fetch the package index of the image anew (it is kept for a week)': {
        'en': 'Fetch the package index of the image anew (it is kept for a week)',
        'de': 'Den Paketindex des Images neu holen (er wird eine Woche behalten)'},
    'Select an image first: its own distribution is searched.': {
        'en': 'Select an image first: its own distribution is searched.',
        'de': 'Wählen Sie zuerst ein Image: Durchsucht wird seine eigene Distribution.'},
    'Type a word to search for.': {
        'en': 'Type a word to search for.',
        'de': 'Geben Sie ein Suchwort ein.'},
    'Searching the packages of {name}… (the first search reads its package index in a container of the image: a minute or two)': {
        'en': 'Searching the packages of {name}… (the first search reads its package index in a container of the image: a minute or two)',
        'de': 'Die Pakete von {name} werden durchsucht… (die erste Suche liest den Paketindex in einem Container des Images: ein, zwei Minuten)'},
    'Searching npm…': {
        'en': 'Searching npm…',
        'de': 'npm wird durchsucht…'},
    "Looking up on PyPI… (the first search downloads PyPI's list of project names, about 30 MB, kept for a day)": {
        'en': "Looking up on PyPI… (the first search downloads PyPI's list of project names, about 30 MB, kept for a day)",
        'de': 'Auf PyPI wird gesucht… (die erste Suche lädt die Liste der Projektnamen von PyPI, etwa 30 MB, und behält sie einen Tag)'},
    'No network: {where} cannot be reached from this computer ({error}).': {
        'en': 'No network: {where} cannot be reached from this computer ({error}).',
        'de': 'Kein Netz: {where} ist von diesem Rechner aus nicht erreichbar ({error}).'},
    'Search cancelled.': {
        'en': 'Search cancelled.',
        'de': 'Suche abgebrochen.'},
    "{name} is {system}. The packages are installed with its own package manager and the network an extension's build has; the result is another of your images, UNCHECKED like this one.": {
        'en': "{name} is {system}. The packages are installed with its own package manager and the network an extension's build has; the result is another of your images, UNCHECKED like this one.",
        'de': '{name} ist {system}. Die Pakete werden mit seinem eigenen Paketmanager und dem Netz installiert, das der Bau einer Erweiterung hat; das Ergebnis ist ein weiteres Ihrer Images, UNCHECKED wie dieses.'},
    'Add it to the packages': {
        'en': 'Add it to the packages',
        'de': 'Zu den Paketen hinzufügen'},
    'Remove the selected package': {
        'en': 'Remove the selected package',
        'de': 'Das gewählte Paket entfernen'},
    "search the image's distribution, e.g. json or ffmpeg": {
        'en': "search the image's distribution, e.g. json or ffmpeg",
        'de': 'Distribution des Images durchsuchen, z. B. json oder ffmpeg'},
    'search npm, e.g. typescript or eslint': {
        'en': 'search npm, e.g. typescript or eslint',
        'de': 'npm durchsuchen, z. B. typescript oder eslint'},
    'search PyPI, e.g. ruff or httpie': {
        'en': 'search PyPI, e.g. ruff or httpie',
        'de': 'PyPI durchsuchen, z. B. ruff oder httpie'},
    "Search the package index of the image's distribution (read once in a container of the image, with the network an extension's build has)": {
        'en': "Search the package index of the image's distribution (read once in a container of the image, with the network an extension's build has)",
        'de': 'Den Paketindex der Distribution des Images durchsuchen (einmal in einem Container des Images gelesen, mit dem Netz, das der Bau einer Erweiterung hat)'},
    'Search the npm registry (registry.npmjs.org) from this computer': {
        'en': 'Search the npm registry (registry.npmjs.org) from this computer',
        'de': 'Die npm-Registry (registry.npmjs.org) von diesem Rechner aus durchsuchen'},
    "Look up the name on PyPI, and names holding the words in PyPI's list of projects (downloaded at most once a day; PyPI has no search API)": {
        'en': "Look up the name on PyPI, and names holding the words in PyPI's list of projects (downloaded at most once a day; PyPI has no search API)",
        'de': 'Den Namen auf PyPI nachschlagen und Namen mit den Wörtern in der Projektliste von PyPI finden (höchstens einmal am Tag geladen; PyPI hat keine Such-API)'},
    'without network: {why}': {
        'en': 'without network: {why}',
        'de': 'ohne Netz: {why}'},
    'Docker Hub': {
        'en': 'Docker Hub',
        'de': 'Docker Hub'},
    'GitHub Container Registry': {
        'en': 'GitHub Container Registry',
        'de': 'GitHub Container Registry'},
    'Quay': {
        'en': 'Quay',
        'de': 'Quay'},
    'Google Container Registry': {
        'en': 'Google Container Registry',
        'de': 'Google Container Registry'},
    "Google's mirror of Docker Hub": {
        'en': "Google's mirror of Docker Hub",
        'de': 'Googles Spiegel von Docker Hub'},
    'Amazon ECR Public': {
        'en': 'Amazon ECR Public',
        'de': 'Amazon ECR Public'},
    'Microsoft Artifact Registry': {
        'en': 'Microsoft Artifact Registry',
        'de': 'Microsoft Artifact Registry'},
    'GitLab': {
        'en': 'GitLab',
        'de': 'GitLab'},
    'Red Hat': {
        'en': 'Red Hat',
        'de': 'Red Hat'},
    '{registry} has no search: type a repository, e.g. org/app.': {
        'en': '{registry} has no search: type a repository, e.g. org/app.',
        'de': '{registry} hat keine Suche: Geben Sie ein Repository ein, z. B. org/app.'},
    'Browse registries': {
        'en': 'Browse registries',
        'de': 'Registrys durchsuchen'},
    'Registry': {
        'en': 'Registry',
        'de': 'Registry'},
    'your registry, e.g. registry.example.org': {
        'en': 'your registry, e.g. registry.example.org',
        'de': 'Ihre Registry, z. B. registry.example.org'},
    'Search the registry': {
        'en': 'Search the registry',
        'de': 'Die Registry durchsuchen'},
    'Search the registry, or look the repository up where it has no search': {
        'en': 'Search the registry, or look the repository up where it has no search',
        'de': 'Die Registry durchsuchen oder, wo sie keine Suche hat, das Repository nachschlagen'},
    'Repositories found': {
        'en': 'Repositories found',
        'de': 'Gefundene Repositorys'},
    'Asking {registry}…': {
        'en': 'Asking {registry}…',
        'de': '{registry} wird gefragt…'},
    '{count} repositories': {
        'en': '{count} repositories',
        'de': '{count} Repositorys'},
    'No network: {registry} cannot be reached from this computer ({error}).': {
        'en': 'No network: {registry} cannot be reached from this computer ({error}).',
        'de': 'Kein Netz: {registry} ist von diesem Rechner aus nicht erreichbar ({error}).'},
    '{registry} has no public repository {name}.': {
        'en': '{registry} has no public repository {name}.',
        'de': '{registry} hat kein öffentliches Repository {name}.'},
    'Reading the tags of {name}…': {
        'en': 'Reading the tags of {name}…',
        'de': 'Die Tags von {name} werden gelesen…'},
    '{count} tags of {name}': {
        'en': '{count} tags of {name}',
        'de': '{count} Tags von {name}'},
    'Add registry': {
        'en': 'Add registry',
        'de': 'Registry hinzufügen'},
    'Add your own registry to this list (kept by the app)': {
        'en': 'Add your own registry to this list (kept by the app)',
        'de': 'Ihre eigene Registry dieser Liste hinzufügen (von der App behalten)'},
    'Stars': {
        'en': 'Stars',
        'de': 'Sterne'},
    'Official': {
        'en': 'Official',
        'de': 'Offiziell'},
    'Add pulls the image once and pins it by its digest (sandbox-ai images pull). Nobody reviewed it: it stays UNCHECKED.': {
        'en': 'Add pulls the image once and pins it by its digest (sandbox-ai images pull). Nobody reviewed it: it stays UNCHECKED.',
        'de': 'Hinzufügen lädt das Image einmal und pinnt es über seinen Digest (sandbox-ai images pull). Niemand hat es geprüft: Es bleibt UNCHECKED.'},
    "Not a registry's host name (e.g. registry.example.org or registry.example.org:5000).": {
        'en': "Not a registry's host name (e.g. registry.example.org or registry.example.org:5000).",
        'de': 'Kein Hostname einer Registry (z. B. registry.example.org oder registry.example.org:5000).'},
    'search, e.g. postgres or redis': {
        'en': 'search, e.g. postgres or redis',
        'de': 'suchen, z. B. postgres oder redis'},
    'repository, e.g. org/app (this registry has no search)': {
        'en': 'repository, e.g. org/app (this registry has no search)',
        'de': 'Repository, z. B. org/app (diese Registry hat keine Suche)'},
    'Image: {reference}': {
        'en': 'Image: {reference}',
        'de': 'Image: {reference}'},
    'Choose a repository and a tag.': {
        'en': 'Choose a repository and a tag.',
        'de': 'Wählen Sie ein Repository und einen Tag.'},
    '{host} (yours) · no search: name and tags': {
        'en': '{host} (yours) · no search: name and tags',
        'de': '{host} (Ihre) · keine Suche: Name und Tags'},
    'official': {
        'en': 'official',
        'de': 'offiziell'},
    'no search: name and tags': {
        'en': 'no search: name and tags',
        'de': 'keine Suche: Name und Tags'},
    'Browse registries…': {
        'en': 'Browse registries…',
        'de': 'Registrys durchsuchen…'},
    'Search Docker Hub, GitHub, Quay, Google, Amazon, Microsoft, GitLab, Red Hat or your own registry, choose a tag, then pull it pinned': {
        'en': 'Search Docker Hub, GitHub, Quay, Google, Amazon, Microsoft, GitLab, Red Hat or your own registry, choose a tag, then pull it pinned',
        'de': 'Docker Hub, GitHub, Quay, Google, Amazon, Microsoft, GitLab, Red Hat oder Ihre eigene Registry durchsuchen, einen Tag wählen und ihn gepinnt holen'},
    'Add OS packages…': {
        'en': 'Add OS packages…',
        'de': 'OS-Pakete hinzufügen…'},
    'Make a new image of yours: the selected one with packages of its own distribution - apk, dnf, apt-get … (sandbox-ai images derive)': {
        'en': 'Make a new image of yours: the selected one with packages of its own distribution - apk, dnf, apt-get … (sandbox-ai images derive)',
        'de': 'Ein neues eigenes Image anlegen: das gewählte mit Paketen seiner eigenen Distribution - apk, dnf, apt-get … (sandbox-ai images derive)'},
    'Not an image reference.': {
        'en': 'Not an image reference.',
        'de': 'Keine Image-Referenz.'},
    'Add an image from a Containerfile': {
        'en': 'Add an image from a Containerfile',
        'de': 'Ein Image aus einem Containerfile hinzufügen'},
    'e.g. tools': {
        'en': 'e.g. tools',
        'de': 'z. B. tools'},
    'the Containerfile (a path on the host chosen)': {
        'en': 'the Containerfile (a path on the host chosen)',
        'de': 'das Containerfile (ein Pfad auf dem gewählten Host)'},
    "the Containerfile's folder": {
        'en': "the Containerfile's folder",
        'de': 'der Ordner des Containerfiles'},
    'Replace an image of this name (build it anew)': {
        'en': 'Replace an image of this name (build it anew)',
        'de': 'Ein Image dieses Namens ersetzen (neu bauen)'},
    'Containerfile': {
        'en': 'Containerfile',
        'de': 'Containerfile'},
    'Build context': {
        'en': 'Build context',
        'de': 'Build-Kontext'},
    'Build and pin': {
        'en': 'Build and pin',
        'de': 'Bauen und pinnen'},
    'Your images': {
        'en': 'Your images',
        'de': 'Eigene Images'},
    'Pull an image once and pin it by its digest: sandbox-ai images pull': {
        'en': 'Pull an image once and pin it by its digest: sandbox-ai images pull',
        'de': 'Ein Image einmal holen und per Digest pinnen: sandbox-ai images pull'},
    'Build your Containerfile, every FROM pulled once and pinned by digest: sandbox-ai images build-image': {
        'en': 'Build your Containerfile, every FROM pulled once and pinned by digest: sandbox-ai images build-image',
        'de': 'Ihr Containerfile bauen, jedes FROM einmal geholt und per Digest gepinnt: sandbox-ai images build-image'},
    'Forget the selected image and remove it from Podman: sandbox-ai images remove': {
        'en': 'Forget the selected image and remove it from Podman: sandbox-ai images remove',
        'de': 'Das gewählte Image vergessen und aus Podman entfernen: sandbox-ai images remove'},
    '{count} images of yours, each UNCHECKED': {
        'en': '{count} images of yours, each UNCHECKED',
        'de': '{count} eigene Images, jedes UNCHECKED'},
    'No images of yours yet: add one from a registry or a Containerfile.': {
        'en': 'No images of yours yet: add one from a registry or a Containerfile.',
        'de': 'Noch keine eigenen Images: Fügen Sie eines aus einer Registry oder einem Containerfile hinzu.'},
    '{name} is added, pinned. {unchecked}': {
        'en': '{name} is added, pinned. {unchecked}',
        'de': '{name} ist hinzugefügt und gepinnt. {unchecked}'},
    'Removing {name}…': {
        'en': 'Removing {name}…',
        'de': '{name} wird entfernt…'},
    "The sandbox's own supervisor (firewall, connection proxy, approvals) runs from this image's programs: choose only an image you trust as much as sandbox-ai's own. The security modes high and paranoid refuse it.": {
        'en': "The sandbox's own supervisor (firewall, connection proxy, approvals) runs from this image's programs: choose only an image you trust as much as sandbox-ai's own. The security modes high and paranoid refuse it.",
        'de': 'Der Supervisor der Sandbox selbst (Firewall, Verbindungs-Proxy, Rückfragen) läuft mit den Programmen dieses Images: Wählen Sie nur ein Image, dem Sie so sehr vertrauen wie dem von sandbox-ai. Die Sicherheitsmodi high und paranoid lehnen es ab.'},
    'You have an image {name} already: choose another name, or replace it.': {
        'en': 'You have an image {name} already: choose another name, or replace it.',
        'de': 'Sie haben schon ein Image {name}: Wählen Sie einen anderen Namen, oder ersetzen Sie es.'},
    'Images from a registry (Docker Hub, quay.io, ghcr.io …) or your own Containerfile: for services beside the agent (Service on the board, --service) and as the base of a variant. Each is pinned when it is added and never pulled at a start; nobody reviewed them (UNCHECKED).': {
        'en': 'Images from a registry (Docker Hub, quay.io, ghcr.io …) or your own Containerfile: for services beside the agent (Service on the board, --service) and as the base of a variant. Each is pinned when it is added and never pulled at a start; nobody reviewed them (UNCHECKED).',
        'de': 'Images aus einer Registry (Docker Hub, quay.io, ghcr.io …) oder aus Ihrem eigenen Containerfile: für Services neben dem Agenten (Service auf dem Board, --service) und als Basis einer Variante. Jedes wird beim Hinzufügen gepinnt und bei einem Start nie geholt; niemand hat sie geprüft (UNCHECKED).'},
    'ID': {
        'en': 'ID',
        'de': 'ID'},
    'Read your images again': {
        'en': 'Read your images again',
        'de': 'Ihre Images neu lesen'},
    '{count} missing from Podman': {
        'en': '{count} missing from Podman',
        'de': '{count} fehlen in Podman'},
    'Pulling {name} (once; it is pinned by its digest)…': {
        'en': 'Pulling {name} (once; it is pinned by its digest)…',
        'de': '{name} wird geholt (einmal; es wird per Digest gepinnt)…'},
    'Building {name} (every FROM pulled once and pinned)…': {
        'en': 'Building {name} (every FROM pulled once and pinned)…',
        'de': '{name} wird gebaut (jedes FROM einmal geholt und gepinnt)…'},
    '{name} is the base of the variants {variants}: give them another base or delete them first.': {
        'en': '{name} is the base of the variants {variants}: give them another base or delete them first.',
        'de': '{name} ist die Basis der Varianten {variants}: Geben Sie ihnen zuerst eine andere Basis, oder löschen Sie sie.'},
    'Remove your image': {
        'en': 'Remove your image',
        'de': 'Eigenes Image entfernen'},
    'sandbox-ai did not remove the image {name}.': {
        'en': 'sandbox-ai did not remove the image {name}.',
        'de': 'sandbox-ai hat das Image {name} nicht entfernt.'},
    '{name} (cannot be a base)': {
        'en': '{name} (cannot be a base)',
        'de': '{name} (kann keine Basis sein)'},
    '{name} (your image, UNCHECKED)': {
        'en': '{name} (your image, UNCHECKED)',
        'de': '{name} (Ihr Image, UNCHECKED)'},
    'Choose the Containerfile': {
        'en': 'Choose the Containerfile',
        'de': 'Das Containerfile wählen'},
    'Choose the build context': {
        'en': 'Choose the build context',
        'de': 'Den Build-Kontext wählen'},
    'This sandbox-ai has no images of your own yet; update it (sandbox-ai update).': {
        'en': 'This sandbox-ai has no images of your own yet; update it (sandbox-ai update).',
        'de': 'Dieses sandbox-ai kennt noch keine eigenen Images; aktualisieren Sie es (sandbox-ai update).'},
    'Cannot list your images: {error}': {
        'en': 'Cannot list your images: {error}',
        'de': 'Ihre Images lassen sich nicht auflisten: {error}'},
    'Forget your image {name} and remove {image} from Podman? Boards and projects whose services use it stop working.': {
        'en': 'Forget your image {name} and remove {image} from Podman? Boards and projects whose services use it stop working.',
        'de': 'Ihr Image {name} vergessen und {image} aus Podman entfernen? Boards und Projekte, deren Services es nutzen, funktionieren dann nicht mehr.'},
    'reviewed': {
        'en': 'reviewed',
        'de': 'geprüft'},
    'registry': {
        'en': 'registry',
        'de': 'Registry'},
    "Not usable as a variant's base: {why}": {
        'en': "Not usable as a variant's base: {why}",
        'de': 'Nicht als Basis einer Variante nutzbar: {why}'},
    'based on your image {name} (UNCHECKED)': {
        'en': 'based on your image {name} (UNCHECKED)',
        'de': 'auf Basis Ihres Images {name} (UNCHECKED)'},
    'Missing from Podman: add it again (replace).': {
        'en': 'Missing from Podman: add it again (replace).',
        'de': 'Fehlt in Podman: Fügen Sie es erneut hinzu (ersetzen).'},
    # == the Kits page's marketplace browser (kits_page.py): `plugins marketplaces --json`, kit actions asked first;
    # the texts the web's Kits page has too read the same (tests/test_web_i18n.py) ==
    '(off)': {
        'en': '(off)',
        'de': '(aus)'},
    "--with-plugins: the kit's plugins of that marketplace go too (else they must be removed first)": {
        'en': "--with-plugins: the kit's plugins of that marketplace go too (else they must be removed first)",
        'de': '--with-plugins: Die Plugins des Kits aus diesem Marktplatz gehen mit (sonst müssen sie zuerst entfernt werden)'},
    'A Codex marketplace does not go into a kit: Import for Claude, if it can.': {
        'en': 'A Codex marketplace does not go into a kit: Import for Claude, if it can.',
        'de': 'Ein Marktplatz von Codex kommt nicht in ein Kit: Für Claude importieren, wenn das geht.'},
    'Add a marketplace to the kit by its source': {
        'en': 'Add a marketplace to the kit by its source',
        'de': 'Einen Marktplatz über seine Quelle zum Kit hinzufügen'},
    'Add the marketplace to the kit': {
        'en': 'Add the marketplace to the kit',
        'de': 'Den Marktplatz zum Kit hinzufügen'},
    'Add the plugin to the kit': {
        'en': 'Add the plugin to the kit',
        'de': 'Das Plugin zum Kit hinzufügen'},
    'Add to the kit': {
        'en': 'Add to the kit',
        'de': 'Zum Kit hinzufügen'},
    'Add {what} to the kit {kit} on {host}? Every later start with that kit gets it.': {
        'en': 'Add {what} to the kit {kit} on {host}? Every later start with that kit gets it.',
        'de': '{what} zum Kit {kit} auf {host} hinzufügen? Jeder spätere Start mit diesem Kit bekommt es.'},
    'Cannot list the marketplaces: {error}': {
        'en': 'Cannot list the marketplaces: {error}',
        'de': 'Die Marktplätze lassen sich nicht auflisten: {error}'},
    'Claude enables no plugin of it here: add the marketplace to the kit instead.': {
        'en': 'Claude enables no plugin of it here: add the marketplace to the kit instead.',
        'de': 'Claude schaltet hier kein Plugin daraus ein: Fügen Sie stattdessen den Marktplatz zum Kit hinzu.'},
    'Claude on that host': {
        'en': 'Claude on that host',
        'de': 'Claude auf diesem Host'},
    'Codex (curated)': {
        'en': 'Codex (curated)',
        'de': 'Codex (kuratiert)'},
    'Codex on that host': {
        'en': 'Codex on that host',
        'de': 'Codex auf diesem Host'},
    'Create a kit of yours first, or use the default kit.': {
        'en': 'Create a kit of yours first, or use the default kit.',
        'de': 'Legen Sie zuerst ein eigenes Kit an, oder nehmen Sie das Standard-Kit.'},
    "Declare Codex's marketplace {marketplace} for Claude, as {name}, in {kit} on {host}?": {
        'en': "Declare Codex's marketplace {marketplace} for Claude, as {name}, in {kit} on {host}?",
        'de': 'Den Marktplatz {marketplace} von Codex für Claude als {name} in {kit} auf {host} angeben?'},
    'Declare the marketplace {marketplace} ({source}) in {kit} on {host}? Its plugins can then be added there.': {
        'en': 'Declare the marketplace {marketplace} ({source}) in {kit} on {host}? Its plugins can then be added there.',
        'de': 'Den Marktplatz {marketplace} ({source}) in {kit} auf {host} angeben? Seine Plugins lassen sich dort dann hinzufügen.'},
    'Declare the marketplace {marketplace} in {kit} on {host} with the plugins Claude enables from it there? Every later start with that kit gets them.': {
        'en': 'Declare the marketplace {marketplace} in {kit} on {host} with the plugins Claude enables from it there? Every later start with that kit gets them.',
        'de': 'Den Marktplatz {marketplace} in {kit} auf {host} angeben, mit den Plugins, die Claude dort daraus einschaltet? Jeder spätere Start mit diesem Kit bekommt sie.'},
    'Disable': {
        'en': 'Disable',
        'de': 'Ausschalten'},
    'Disable the plugin in the kit': {
        'en': 'Disable the plugin in the kit',
        'de': 'Das Plugin im Kit ausschalten'},
    'Enable': {
        'en': 'Enable',
        'de': 'Einschalten'},
    'Enable the plugin in the kit': {
        'en': 'Enable the plugin in the kit',
        'de': 'Das Plugin im Kit einschalten'},
    "Every plugin marketplace on {host}: sandbox-ai's own, those the kits declare, and those Claude, Codex and OpenCode already know there. Pick one to see its plugins; what you add, enable, disable or remove changes the kit chosen here. The agents' own configuration is only read.": {
        'en': "Every plugin marketplace on {host}: sandbox-ai's own, those the kits declare, and those Claude, Codex and OpenCode already know there. Pick one to see its plugins; what you add, enable, disable or remove changes the kit chosen here. The agents' own configuration is only read.",
        'de': 'Jeder Plugin-Marktplatz auf {host}: der eigene von sandbox-ai, die, die die Kits angeben, und die, die Claude, Codex und OpenCode dort schon kennen. Wählen Sie einen, um seine Plugins zu sehen; was Sie hinzufügen, einschalten, ausschalten oder entfernen, ändert das hier gewählte Kit. Die eigene Konfiguration der Agenten wird nur gelesen.'},
    'Fetch the plugin lists': {
        'en': 'Fetch the plugin lists',
        'de': 'Plugin-Listen holen'},
    'Filter by name or description': {
        'en': 'Filter by name or description',
        'de': 'Nach Name oder Beschreibung filtern'},
    'Filter the plugins': {
        'en': 'Filter the plugins',
        'de': 'Plugins filtern'},
    'Import for Claude': {
        'en': 'Import for Claude',
        'de': 'Für Claude importieren'},
    "Import with Claude's plugins": {
        'en': "Import with Claude's plugins",
        'de': 'Mit den Plugins von Claude importieren'},
    'It is in the kit already.': {
        'en': 'It is in the kit already.',
        'de': 'Es ist schon im Kit.'},
    'It is off in this kit already.': {
        'en': 'It is off in this kit already.',
        'de': 'Es ist in diesem Kit schon aus.'},
    'It is on in this kit already.': {
        'en': 'It is on in this kit already.',
        'de': 'Es ist in diesem Kit schon an.'},
    'Its plugin list is not fetched yet: only the plugins a kit or the agent names are shown.': {
        'en': 'Its plugin list is not fetched yet: only the plugins a kit or the agent names are shown.',
        'de': 'Seine Plugin-Liste ist noch nicht geholt: Nur die Plugins, die ein Kit oder der Agent nennt, werden gezeigt.'},
    'Its plugins cannot go into a kit: {why}': {
        'en': 'Its plugins cannot go into a kit: {why}',
        'de': 'Seine Plugins können nicht in ein Kit: {why}'},
    'Marketplace': {
        'en': 'Marketplace',
        'de': 'Marktplatz'},
    'Marketplace added to {kit}': {
        'en': 'Marketplace added to {kit}',
        'de': 'Marktplatz zu {kit} hinzugefügt'},
    'Marketplaces': {
        'en': 'Marketplaces',
        'de': 'Marktplätze'},
    'Not an npm package a kit can name.': {
        'en': 'Not an npm package a kit can name.',
        'de': 'Kein npm-Paket, das ein Kit nennen kann.'},
    "Not in Claude's format: it cannot be imported for Claude.": {
        'en': "Not in Claude's format: it cannot be imported for Claude.",
        'de': 'Nicht im Format von Claude: Er lässt sich nicht für Claude importieren.'},
    'Not in this kit (and the default kit does not enable it).': {
        'en': 'Not in this kit (and the default kit does not enable it).',
        'de': 'Nicht in diesem Kit (und das Standard-Kit schaltet es nicht ein).'},
    'Not in this kit.': {
        'en': 'Not in this kit.',
        'de': 'Nicht in diesem Kit.'},
    'Not in this kit: add it first.': {
        'en': 'Not in this kit: add it first.',
        'de': 'Nicht in diesem Kit: Fügen Sie es zuerst hinzu.'},
    'OpenCode has no marketplaces: add its npm plugins below.': {
        'en': 'OpenCode has no marketplaces: add its npm plugins below.',
        'de': 'OpenCode hat keine Marktplätze: Fügen Sie seine npm-Plugins unten hinzu.'},
    "OpenCode's npm plugins": {
        'en': "OpenCode's npm plugins",
        'de': 'Die npm-Plugins von OpenCode'},
    "OpenCode's plugin modules there (a kit takes one as a hook, below):": {
        'en': "OpenCode's plugin modules there (a kit takes one as a hook, below):",
        'de': 'Die Plugin-Module von OpenCode dort (ein Kit nimmt eines als Hook, unten):'},
    'Plugin added to {kit}': {
        'en': 'Plugin added to {kit}',
        'de': 'Plugin zu {kit} hinzugefügt'},
    'Plugins': {
        'en': 'Plugins',
        'de': 'Plugins'},
    'Plugins of the marketplace': {
        'en': 'Plugins of the marketplace',
        'de': 'Plugins des Marktplatzes'},
    'Plugins of {marketplace} ({agent})': {
        'en': 'Plugins of {marketplace} ({agent})',
        'de': 'Plugins von {marketplace} ({agent})'},
    'Reading the marketplaces of {host}…': {
        'en': 'Reading the marketplaces of {host}…',
        'de': 'Die Marktplätze von {host} werden gelesen…'},
    'Remove from the kit…': {
        'en': 'Remove from the kit…',
        'de': 'Aus dem Kit entfernen…'},
    'Remove the marketplace from the kit': {
        'en': 'Remove the marketplace from the kit',
        'de': 'Den Marktplatz aus dem Kit entfernen'},
    'Remove the plugin from the kit': {
        'en': 'Remove the plugin from the kit',
        'de': 'Das Plugin aus dem Kit entfernen'},
    'Remove the {kind} {value} for {agent} from the kit {kit} on {host}?': {
        'en': 'Remove the {kind} {value} for {agent} from the kit {kit} on {host}?',
        'de': '{kind} {value} für {agent} aus dem Kit {kit} auf {host} entfernen?'},
    'Select a marketplace first.': {
        'en': 'Select a marketplace first.',
        'de': 'Wählen Sie zuerst einen Marktplatz.'},
    'Select a marketplace to see its plugins.': {
        'en': 'Select a marketplace to see its plugins.',
        'de': 'Wählen Sie einen Marktplatz, um seine Plugins zu sehen.'},
    'Select a plugin first.': {
        'en': 'Select a plugin first.',
        'de': 'Wählen Sie zuerst ein Plugin.'},
    'Take a skill, plugin or hook out of the kit (of the default kit: a plugin)': {
        'en': 'Take a skill, plugin or hook out of the kit (of the default kit: a plugin)',
        'de': 'Einen Skill, ein Plugin oder einen Hook aus dem Kit nehmen (aus dem Standard-Kit: ein Plugin)'},
    'Take the marketplace {marketplace} out of {kit} on {host}? A plugin of it the kit still names must be removed first.': {
        'en': 'Take the marketplace {marketplace} out of {kit} on {host}? A plugin of it the kit still names must be removed first.',
        'de': 'Den Marktplatz {marketplace} aus {kit} auf {host} nehmen? Ein Plugin daraus, das das Kit noch nennt, muss zuerst entfernt werden.'},
    'Take the marketplace {marketplace} with its plugins out of {kit} on {host}? Every later start with that kit goes without them.': {
        'en': 'Take the marketplace {marketplace} with its plugins out of {kit} on {host}? Every later start with that kit goes without them.',
        'de': 'Den Marktplatz {marketplace} mit seinen Plugins aus {kit} auf {host} nehmen? Jeder spätere Start mit diesem Kit kommt ohne sie aus.'},
    'Take {what} out of the kit {name}? Every later start with this kit is without it.': {
        'en': 'Take {what} out of the kit {name}? Every later start with this kit is without it.',
        'de': '{what} aus dem Kit {name} nehmen? Jeder spätere Start mit diesem Kit kommt ohne aus.'},
    'The default kit is part of every sandbox: it is not deleted; its skills are edited in its folder: {path}': {
        'en': 'The default kit is part of every sandbox: it is not deleted; its skills are edited in its folder: {path}',
        'de': 'Das Standard-Kit gehört zu jeder Sandbox: Es wird nicht gelöscht; seine Skills werden in seinem Ordner bearbeitet: {path}'},
    "The default kit's plugins and marketplaces change here; its skills and hooks are edited in its folder: {path}. A skill or hook you add goes to a kit of yours: you choose it (or a new one) first.": {
        'en': "The default kit's plugins and marketplaces change here; its skills and hooks are edited in its folder: {path}. A skill or hook you add goes to a kit of yours: you choose it (or a new one) first.",
        'de': 'Plugins und Marktplätze des Standard-Kits ändern sich hier; seine Skills und Hooks werden in seinem Ordner bearbeitet: {path}. Ein Skill oder Hook, den Sie hinzufügen, kommt in ein eigenes Kit: Sie wählen es (oder ein neues) zuerst.'},
    'The kit declares it already.': {
        'en': 'The kit declares it already.',
        'de': 'Das Kit gibt ihn schon an.'},
    'The kit does not declare it.': {
        'en': 'The kit does not declare it.',
        'de': 'Das Kit gibt ihn nicht an.'},
    'The kit the marketplace actions change': {
        'en': 'The kit the marketplace actions change',
        'de': 'Das Kit, das die Aktionen der Marktplätze ändern'},
    'The marketplaces are not read yet: Refresh.': {
        'en': 'The marketplaces are not read yet: Refresh.',
        'de': 'Die Marktplätze sind noch nicht gelesen: Neu laden.'},
    'The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78): update the host (Hosts › Update sandbox-ai). Its kits on the tab Kits work as before.': {
        'en': 'The sandbox-ai on {host} has no marketplace browser yet (it came with 0.1.78): update the host (Hosts › Update sandbox-ai). Its kits on the tab Kits work as before.',
        'de': 'Das sandbox-ai auf {host} hat noch keinen Marktplatz-Browser (er kam mit 0.1.78): Aktualisieren Sie den Host (Hosts › sandbox-ai aktualisieren). Seine Kits auf dem Reiter Kits funktionieren wie bisher.'},
    'This host has no marketplace browser yet: update it.': {
        'en': 'This host has no marketplace browser yet: update it.',
        'de': 'Dieser Host hat noch keinen Marktplatz-Browser: Aktualisieren Sie ihn.'},
    'This kit': {
        'en': 'This kit',
        'de': 'Dieses Kit'},
    'This sandbox-ai has no marketplace browser yet (it came with 0.1.78); update it with: sandbox-ai update': {
        'en': 'This sandbox-ai has no marketplace browser yet (it came with 0.1.78); update it with: sandbox-ai update',
        'de': 'Dieses sandbox-ai hat noch keinen Marktplatz-Browser (er kam mit 0.1.78); aktualisieren Sie es mit: sandbox-ai update'},
    'Turn {plugin} off in every start with {kit} on {host}, though the default kit enables it?': {
        'en': 'Turn {plugin} off in every start with {kit} on {host}, though the default kit enables it?',
        'de': '{plugin} in jedem Start mit {kit} auf {host} ausschalten, obwohl das Standard-Kit es einschaltet?'},
    'Turn {plugin} off in every start with {kit} on {host}? It stays in the kit (and installed).': {
        'en': 'Turn {plugin} off in every start with {kit} on {host}? It stays in the kit (and installed).',
        'de': '{plugin} in jedem Start mit {kit} auf {host} ausschalten? Es bleibt im Kit (und installiert).'},
    'Turn {plugin} on in every start with {kit} on {host}?': {
        'en': 'Turn {plugin} on in every start with {kit} on {host}?',
        'de': '{plugin} in jedem Start mit {kit} auf {host} einschalten?'},
    "What you add, enable, disable or remove below changes this kit: the default kit (every sandbox) or one of yours; sandbox-ai's built-in kits are read-only": {
        'en': "What you add, enable, disable or remove below changes this kit: the default kit (every sandbox) or one of yours; sandbox-ai's built-in kits are read-only",
        'de': 'Was Sie unten hinzufügen, einschalten, ausschalten oder entfernen, ändert dieses Kit: das Standard-Kit (jede Sandbox) oder eines Ihrer Kits; die eingebauten Kits von sandbox-ai sind schreibgeschützt'},
    'With its plugins': {
        'en': 'With its plugins',
        'de': 'Mit seinen Plugins'},
    'a kit': {
        'en': 'a kit',
        'de': 'ein Kit'},
    'declared in {kit}': {
        'en': 'declared in {kit}',
        'de': 'angegeben in {kit}'},
    'in no kit': {
        'en': 'in no kit',
        'de': 'in keinem Kit'},
    'in opencode.json': {
        'en': 'in opencode.json',
        'de': 'in opencode.json'},
    'installed ({version})': {
        'en': 'installed ({version})',
        'de': 'installiert ({version})'},
    'kit {kit} ({agent}): {error}': {
        'en': 'kit {kit} ({agent}): {error}',
        'de': 'Kit {kit} ({agent}): {error}'},
    'not for a kit: {why}': {
        'en': 'not for a kit: {why}',
        'de': 'nicht für ein Kit: {why}'},
    'not in its plugin list (named by a kit or the agent)': {
        'en': 'not in its plugin list (named by a kit or the agent)',
        'de': 'nicht in seiner Plugin-Liste (von einem Kit oder dem Agenten genannt)'},
    'off in {kit}': {
        'en': 'off in {kit}',
        'de': 'aus in {kit}'},
    'off: {list}': {
        'en': 'off: {list}',
        'de': 'aus: {list}'},
    'on in {kit}': {
        'en': 'on in {kit}',
        'de': 'an in {kit}'},
    'plugin store': {
        'en': 'plugin store',
        'de': 'Plugin-Speicher'},
    'sandbox-ai kits add-marketplace: a Claude plugin marketplace from GitHub (OWNER/REPO) or a Git server (https://…)': {
        'en': 'sandbox-ai kits add-marketplace: a Claude plugin marketplace from GitHub (OWNER/REPO) or a Git server (https://…)',
        'de': 'sandbox-ai kits add-marketplace: ein Plugin-Marktplatz für Claude von GitHub (OWNER/REPO) oder einem Git-Server (https://…)'},
    'sandbox-ai kits add-marketplace: the kit declares the marketplace with the source it has here; its plugins can then be added': {
        'en': 'sandbox-ai kits add-marketplace: the kit declares the marketplace with the source it has here; its plugins can then be added',
        'de': 'sandbox-ai kits add-marketplace: Das Kit gibt den Marktplatz mit der Quelle an, die er hier hat; seine Plugins lassen sich dann hinzufügen'},
    'sandbox-ai kits disable-plugin: declared (and installed) but off with the kit; it can turn off a plugin the default kit enables': {
        'en': 'sandbox-ai kits disable-plugin: declared (and installed) but off with the kit; it can turn off a plugin the default kit enables',
        'de': 'sandbox-ai kits disable-plugin: angegeben (und installiert), aber aus mit dem Kit; so lässt sich auch ein Plugin ausschalten, das das Standard-Kit einschaltet'},
    'sandbox-ai kits enable-plugin: on again in every start with the kit': {
        'en': 'sandbox-ai kits enable-plugin: on again in every start with the kit',
        'de': 'sandbox-ai kits enable-plugin: wieder an in jedem Start mit dem Kit'},
    "sandbox-ai kits import-marketplace: the marketplace as Claude has it here (with the plugins Claude enables from it), or a Codex marketplace in Claude's format, for Claude": {
        'en': "sandbox-ai kits import-marketplace: the marketplace as Claude has it here (with the plugins Claude enables from it), or a Codex marketplace in Claude's format, for Claude",
        'de': 'sandbox-ai kits import-marketplace: der Marktplatz, wie Claude ihn hier hat (mit den Plugins, die Claude daraus einschaltet), oder ein Marktplatz von Codex im Format von Claude, für Claude'},
    'sandbox-ai kits remove-marketplace: asked first': {
        'en': 'sandbox-ai kits remove-marketplace: asked first',
        'de': 'sandbox-ai kits remove-marketplace: mit Rückfrage'},
    'sandbox-ai kits remove-plugin: out of the kit': {
        'en': 'sandbox-ai kits remove-plugin: out of the kit',
        'de': 'sandbox-ai kits remove-plugin: aus dem Kit'},
    "sandbox-ai's own": {
        'en': "sandbox-ai's own",
        'de': 'der eigene von sandbox-ai'},
    'suggested': {
        'en': 'suggested',
        'de': 'vorgeschlagen'},
    'the agent enables it': {
        'en': 'the agent enables it',
        'de': 'beim Agenten eingeschaltet'},
    'the agent has it installed': {
        'en': 'the agent has it installed',
        'de': 'beim Agenten installiert'},
    'the agent has it off': {
        'en': 'the agent has it off',
        'de': 'beim Agenten ausgeschaltet'},
    'the default kit': {
        'en': 'the default kit',
        'de': 'das Standard-Kit'},
    'the default kit (every sandbox)': {
        'en': 'the default kit (every sandbox)',
        'de': 'das Standard-Kit (jede Sandbox)'},
    '{count} (list not fetched)': {
        'en': '{count} (list not fetched)',
        'de': '{count} (Liste nicht geholt)'},
    '{count} marketplaces on {host}': {
        'en': '{count} marketplaces on {host}',
        'de': '{count} Marktplätze auf {host}'},
    "{kit} is one of sandbox-ai's built-in kits and read-only: choose the default kit or one of yours (New kit…).": {
        'en': "{kit} is one of sandbox-ai's built-in kits and read-only: choose the default kit or one of yours (New kit…).",
        'de': '{kit} ist eines der eingebauten Kits von sandbox-ai und schreibgeschützt: Wählen Sie das Standard-Kit oder eines Ihrer Kits (Neues Kit…).'},
    '{kit}: removed {value}': {
        'en': '{kit}: removed {value}',
        'de': '{kit}: {value} entfernt'},
    '{kit}: {plugin} disabled': {
        'en': '{kit}: {plugin} disabled',
        'de': '{kit}: {plugin} ausgeschaltet'},
    '{kit}: {plugin} enabled': {
        'en': '{kit}: {plugin} enabled',
        'de': '{kit}: {plugin} eingeschaltet'},
    '{name} (built-in, read-only)': {
        'en': '{name} (built-in, read-only)',
        'de': '{name} (eingebaut, schreibgeschützt)'},
    # == the LLM servers page: a models table with Use as default, Edit…, Test connection, the name checked as
    # it is typed (llm_page.py, wizard_llm.py) ==
    'the CA kept now': {
        'en': 'the CA kept now',
        'de': 'die jetzt hinterlegte CA'},
    'a CA is kept and stays; name a PEM file of that host to replace it': {
        'en': 'a CA is kept and stays; name a PEM file of that host to replace it',
        'de': 'Eine CA ist hinterlegt und bleibt; zum Ersetzen eine PEM-Datei dieses Hosts angeben'},
    "1-32 letters A-Z or a-z, digits, '_' or '-'; a digit may come first, '-' and '_' not. It is what --llm NAME names.": {
        'en': "1-32 letters A-Z or a-z, digits, '_' or '-'; a digit may come first, '-' and '_' not. It is what --llm NAME names.",
        'de': "1-32 Buchstaben A-Z oder a-z, Ziffern, '_' oder '-'; eine Ziffer darf am Anfang stehen, '-' und '_' nicht. Das ist der NAME in --llm NAME."},
    "A server's name is at most 32 characters; this one has {count}.": {
        'en': "A server's name is at most 32 characters; this one has {count}.",
        'de': 'Der Name eines Servers hat höchstens 32 Zeichen; dieser hat {count}.'},
    "A server's name starts with a letter or a digit, not '{char}'.": {
        'en': "A server's name starts with a letter or a digit, not '{char}'.",
        'de': "Der Name eines Servers beginnt mit einem Buchstaben oder einer Ziffer, nicht mit '{char}'."},
    "Change the server's settings, the others kept (sandbox-ai llm add --replace); a double-click does it too": {
        'en': "Change the server's settings, the others kept (sandbox-ai llm add --replace); a double-click does it too",
        'de': 'Die Einstellungen des Servers ändern, die übrigen bleiben (sandbox-ai llm add --replace); ein Doppelklick tut es auch'},
    "Give the server a name: 1-32 letters, digits, '_' or '-', e.g. {example}.": {
        'en': "Give the server a name: 1-32 letters, digits, '_' or '-', e.g. {example}.",
        'de': "Geben Sie dem Server einen Namen: 1-32 Buchstaben, Ziffern, '_' oder '-', z. B. {example}."},
    "Not allowed in a server's name: {char}. A name holds only the letters A-Z and a-z, digits, '_' and '-' (a digit may come first).": {
        'en': "Not allowed in a server's name: {char}. A name holds only the letters A-Z and a-z, digits, '_' and '-' (a digit may come first).",
        'de': "Im Namen eines Servers nicht erlaubt: {char}. Ein Name besteht nur aus den Buchstaben A-Z und a-z, Ziffern, '_' und '-' (eine Ziffer darf am Anfang stehen)."},
    "Take this name instead (the characters a name cannot hold as '-')": {
        'en': "Take this name instead (the characters a name cannot hold as '-')",
        'de': "Stattdessen diesen Namen nehmen (die Zeichen, die ein Name nicht enthalten kann, als '-')"},
    '(Tested without its key: a server that needs one refuses this test; llm check uses the key once it is saved.)': {
        'en': '(Tested without its key: a server that needs one refuses this test; llm check uses the key once it is saved.)',
        'de': '(Ohne seinen Schlüssel getestet: ein Server, der einen braucht, lehnt diesen Test ab; llm check verwendet den Schlüssel, sobald er gespeichert ist.)'},
    'A server keeps its name: add one under another name, then remove this one': {
        'en': 'A server keeps its name: add one under another name, then remove this one',
        'de': 'Ein Server behält seinen Namen: einen unter anderem Namen hinzufügen, dann diesen entfernen'},
    'A server named {name} is registered on this host already: tick “Replace an LLM server of that name” below, or cancel and use Edit… in the list.': {
        'en': 'A server named {name} is registered on this host already: tick “Replace an LLM server of that name” below, or cancel and use Edit… in the list.',
        'de': 'Ein Server namens {name} ist auf diesem Host schon eingetragen: unten „Einen LLM-Server dieses Namens ersetzen“ ankreuzen, oder abbrechen und in der Liste Bearbeiten… verwenden.'},
    'An OpenAI-compatible server cannot be tested before it is saved.': {
        'en': 'An OpenAI-compatible server cannot be tested before it is saved.',
        'de': 'Ein OpenAI-kompatibler Server lässt sich vor dem Speichern nicht testen.'},
    'Anthropic Messages API': {
        'en': 'Anthropic Messages API',
        'de': 'Anthropic-Messages-API'},
    'Ask the server for its models now, without saving it (sandbox-ai wizard models), and offer them as the default model': {
        'en': 'Ask the server for its models now, without saving it (sandbox-ai wizard models), and offer them as the default model',
        'de': 'Den Server jetzt nach seinen Modellen fragen, ohne ihn zu speichern (sandbox-ai wizard models), und sie als Standardmodell anbieten'},
    'Asking the server…': {
        'en': 'Asking the server…',
        'de': 'Der Server wird gefragt…'},
    'Change the LLM server {name}? Every start that uses it gets the new settings:\n{changes}': {
        'en': 'Change the LLM server {name}? Every start that uses it gets the new settings:\n{changes}',
        'de': 'Den LLM-Server {name} ändern? Jeder Start, der ihn verwendet, bekommt die neuen Einstellungen:\n{changes}'},
    'Changing {name}…': {
        'en': 'Changing {name}…',
        'de': '{name} wird geändert…'},
    'Context': {
        'en': 'Context',
        'de': 'Kontext'},
    'Copied {value}: start with --llm {value}': {
        'en': 'Copied {value}: start with --llm {value}',
        'de': '{value} kopiert: starten mit --llm {value}'},
    'Copy NAME:MODEL': {
        'en': 'Copy NAME:MODEL',
        'de': 'NAME:MODELL kopieren'},
    'Copy the value for --llm that starts with the selected model': {
        'en': 'Copy the value for --llm that starts with the selected model',
        'de': 'Den Wert für --llm kopieren, der mit dem ausgewählten Modell startet'},
    'Could not change {name}: {error}': {
        'en': 'Could not change {name}: {error}',
        'de': '{name} konnte nicht geändert werden: {error}'},
    'Could not read {name}: {error}': {
        'en': 'Could not read {name}: {error}',
        'de': '{name} konnte nicht gelesen werden: {error}'},
    'Default model': {
        'en': 'Default model',
        'de': 'Standardmodell'},
    'Edit LLM server': {
        'en': 'Edit LLM server',
        'de': 'LLM-Server bearbeiten'},
    'Edit the LLM server {name} on {host}': {
        'en': 'Edit the LLM server {name} on {host}',
        'de': 'Den LLM-Server {name} auf {host} bearbeiten'},
    'Edit the server': {
        'en': 'Edit the server',
        'de': 'Den Server bearbeiten'},
    'Filter the models': {
        'en': 'Filter the models',
        'de': 'Modelle filtern'},
    'It is the default model already.': {
        'en': 'It is the default model already.',
        'de': 'Es ist schon das Standardmodell.'},
    'Key secret': {
        'en': 'Key secret',
        'de': 'Geheimnis des Schlüssels'},
    'Make the selected model the one a start uses when --llm names none (sandbox-ai llm add --replace --model, the other settings kept)': {
        'en': 'Make the selected model the one a start uses when --llm names none (sandbox-ai llm add --replace --model, the other settings kept)',
        'de': 'Das ausgewählte Modell zu dem machen, das ein Start verwendet, wenn --llm keines nennt (sandbox-ai llm add --replace --model, die übrigen Einstellungen bleiben)'},
    'Not changed.': {
        'en': 'Not changed.',
        'de': 'Nicht geändert.'},
    'Not reachable: {error}': {
        'en': 'Not reachable: {error}',
        'de': 'Nicht erreichbar: {error}'},
    'Not saved.': {
        'en': 'Not saved.',
        'de': 'Nicht gespeichert.'},
    'Not saved: plain http outside the local networks was not allowed.': {
        'en': 'Not saved: plain http outside the local networks was not allowed.',
        'de': 'Nicht gespeichert: unverschlüsseltes http außerhalb der lokalen Netze wurde nicht erlaubt.'},
    'Params': {
        'en': 'Params',
        'de': 'Parameter'},
    'Plain http outside the local networks': {
        'en': 'Plain http outside the local networks',
        'de': 'Unverschlüsseltes http außerhalb der lokalen Netze'},
    'Quant': {
        'en': 'Quant',
        'de': 'Quant.'},
    'Reachable, but the server lists no models: load or pull one first.': {
        'en': 'Reachable, but the server lists no models: load or pull one first.',
        'de': 'Erreichbar, aber der Server nennt keine Modelle: zuerst eines laden oder holen.'},
    # == what an LLM server has loaded and uses now (sandbox-ai llm status; llm_page.py, wizard_llm.py); the texts the
    # web's LLM page has too read the same (tests/test_web_i18n.py) ==
    'VRAM {size} of {total}': {
        'en': 'VRAM {size} of {total}',
        'de': 'VRAM {size} von {total}'},
    'VRAM {size}': {
        'en': 'VRAM {size}',
        'de': 'VRAM {size}'},
    'RAM {size}': {
        'en': 'RAM {size}',
        'de': 'RAM {size}'},
    '{size} VRAM free': {
        'en': '{size} VRAM free',
        'de': '{size} VRAM frei'},
    'KV cache {percent} %': {
        'en': 'KV cache {percent} %',
        'de': 'KV-Cache {percent} %'},
    'CPU KV cache {percent} %': {
        'en': 'CPU KV cache {percent} %',
        'de': 'CPU-KV-Cache {percent} %'},
    'requests: {running} running, {waiting} waiting': {
        'en': 'requests: {running} running, {waiting} waiting',
        'de': 'Anfragen: {running} laufen, {waiting} warten'},
    '{count} slots': {
        'en': '{count} slots',
        'de': '{count} Slots'},
    '{size} in memory': {
        'en': '{size} in memory',
        'de': '{size} im Speicher'},
    'context {tokens}': {
        'en': 'context {tokens}',
        'de': 'Kontext {tokens}'},
    'as it is loaded': {
        'en': 'as it is loaded',
        'de': 'so wie es geladen ist'},
    "its Modelfile's num_ctx": {
        'en': "its Modelfile's num_ctx",
        'de': 'num_ctx seines Modelfiles'},
    "Ollama's default window for a model that is not loaded (OLLAMA_CONTEXT_LENGTH on the server; its API does not say it): the start learns it by loading the model": {
        'en': "Ollama's default window for a model that is not loaded (OLLAMA_CONTEXT_LENGTH on the server; its API does not say it): the start learns it by loading the model",
        'de': 'Ollamas Standardfenster für ein nicht geladenes Modell (OLLAMA_CONTEXT_LENGTH auf dem Server; seine API nennt es nicht): der Start erfährt es, indem er das Modell lädt'},
    '{tokens} tokens, as Ollama serves it ({how})': {
        'en': '{tokens} tokens, as Ollama serves it ({how})',
        'de': '{tokens} Tokens, wie Ollama es bereitstellt ({how})'},
    'not reachable: {error}': {
        'en': 'not reachable: {error}',
        'de': 'nicht erreichbar: {error}'},
    'what is loaded is not reported': {
        'en': 'what is loaded is not reported',
        'de': 'was geladen ist, wird nicht gemeldet'},
    'no model loaded': {
        'en': 'no model loaded',
        'de': 'kein Modell geladen'},
    'loaded: {models}': {
        'en': 'loaded: {models}',
        'de': 'geladen: {models}'},
    'not reported: {what}': {
        'en': 'not reported: {what}',
        'de': 'nicht gemeldet: {what}'},
    'Loaded: {model}': {
        'en': 'Loaded: {model}',
        'de': 'Geladen: {model}'},
    'unloaded at {time}': {
        'en': 'unloaded at {time}',
        'de': 'entladen um {time}'},
    'read at {time} (UTC)': {
        'en': 'read at {time} (UTC)',
        'de': 'gelesen um {time} (UTC)'},
    'Not reported by its API: {what}': {
        'en': 'Not reported by its API: {what}',
        'de': 'Von seiner API nicht gemeldet: {what}'},
    'llama-server --metrics also reports the requests waiting.': {
        'en': 'llama-server --metrics also reports the requests waiting.',
        'de': 'llama-server --metrics meldet auch die wartenden Anfragen.'},
    'the loaded models': {
        'en': 'the loaded models',
        'de': 'die geladenen Modelle'},
    'VRAM/RAM use': {
        'en': 'VRAM/RAM use',
        'de': 'VRAM-/RAM-Belegung'},
    'KV cache': {
        'en': 'KV cache',
        'de': 'KV-Cache'},
    'requests': {
        'en': 'requests',
        'de': 'Anfragen'},
    "the host's total RAM/VRAM": {
        'en': "the host's total RAM/VRAM",
        'de': 'gesamter RAM/VRAM des Hosts'},
    'Now: {status}': {
        'en': 'Now: {status}',
        'de': 'Jetzt: {status}'},
    'The sandbox-ai there does not know llm status yet: update the host (Hosts › Update sandbox-ai).': {
        'en': 'The sandbox-ai there does not know llm status yet: update the host (Hosts › Update sandbox-ai).',
        'de': 'Das sandbox-ai dort kennt llm status noch nicht: Aktualisieren Sie den Host (Hosts › sandbox-ai aktualisieren).'},
    'What the servers have loaded and use now': {
        'en': 'What the servers have loaded and use now',
        'de': 'Was die Server jetzt geladen haben und belegen'},
    'What the servers have loaded now could not be read: {error}': {
        'en': 'What the servers have loaded now could not be read: {error}',
        'de': 'Was die Server jetzt geladen haben, konnte nicht gelesen werden: {error}'},
    "The LLM server's status": {
        'en': "The LLM server's status",
        'de': 'Der Zustand des LLM-Servers'},
    'LLM server {value}: reading its status…': {
        'en': 'LLM server {value}: reading its status…',
        'de': 'LLM-Server {value}: Sein Zustand wird gelesen…'},
    'no status of {name}': {
        'en': 'no status of {name}',
        'de': 'kein Zustand von {name}'},
    'LLM server {value}: its status could not be read: {error}': {
        'en': 'LLM server {value}: its status could not be read: {error}',
        'de': 'LLM-Server {value}: Sein Zustand konnte nicht gelesen werden: {error}'},
    'LLM server {value}: {status}': {
        'en': 'LLM server {value}: {status}',
        'de': 'LLM-Server {value}: {status}'},
    'Reachable: {count} models, {loaded} loaded. Choose the default model below (or leave it empty).': {
        'en': 'Reachable: {count} models, {loaded} loaded. Choose the default model below (or leave it empty).',
        'de': 'Erreichbar: {count} Modelle, {loaded} geladen. Wählen Sie unten das Standardmodell (oder lassen Sie es leer).'},
    'Reading {name}…': {
        'en': 'Reading {name}…',
        'de': '{name} wird gelesen…'},
    'Result of the test': {
        'en': 'Result of the test',
        'de': 'Ergebnis des Tests'},
    'Saving…': {
        'en': 'Saving…',
        'de': 'Wird gespeichert…'},
    'Select a model first.': {
        'en': 'Select a model first.',
        'de': 'Wählen Sie zuerst ein Modell.'},
    'Show only the models whose name holds this text': {
        'en': 'Show only the models whose name holds this text',
        'de': 'Nur die Modelle zeigen, deren Name diesen Text enthält'},
    'Test connection': {
        'en': 'Test connection',
        'de': 'Verbindung testen'},
    'The model a start uses when --llm names none (optional): type it, or choose one Test connection listed': {
        'en': 'The model a start uses when --llm names none (optional): type it, or choose one Test connection listed',
        'de': 'Das Modell, das ein Start verwendet, wenn --llm keines nennt (optional): eintippen oder eines wählen, das Verbindung testen aufgelistet hat'},
    'The models the server offers now: choose its default model there': {
        'en': 'The models the server offers now: choose its default model there',
        'de': 'Die Modelle, die der Server jetzt anbietet: dort sein Standardmodell wählen'},
    'Use as default': {
        'en': 'Use as default',
        'de': 'Als Standard verwenden'},
    'Use {name}': {
        'en': 'Use {name}',
        'de': '{name} verwenden'},
    'What is wrong with the name': {
        'en': 'What is wrong with the name',
        'de': 'Was am Namen nicht stimmt'},
    'a space': {
        'en': 'a space',
        'de': 'ein Leerzeichen'},
    'not an LLM server': {
        'en': 'not an LLM server',
        'de': 'kein LLM-Server'},
    'sandbox-ai llm add refused it: {error}': {
        'en': 'sandbox-ai llm add refused it: {error}',
        'de': 'sandbox-ai llm add hat abgelehnt: {error}'},
    'the default model of {name}': {
        'en': 'the default model of {name}',
        'de': 'das Standardmodell von {name}'},
    '{count} loaded': {
        'en': '{count} loaded',
        'de': '{count} geladen'},
    '{model} is the default model of {name} already.': {
        'en': '{model} is the default model of {name} already.',
        'de': '{model} ist schon das Standardmodell von {name}.'},
    '{model} is the default model of {name} now.': {
        'en': '{model} is the default model of {name} now.',
        'de': '{model} ist jetzt das Standardmodell von {name}.'},
    '{name}: nothing changed.': {
        'en': '{name}: nothing changed.',
        'de': '{name}: nichts geändert.'},
    '{reason} It is checked with sandbox-ai llm check (its key, TLS and CA) once it is saved.': {
        'en': '{reason} It is checked with sandbox-ai llm check (its key, TLS and CA) once it is saved.',
        'de': '{reason} Er wird mit sandbox-ai llm check (Schlüssel, TLS und CA) geprüft, sobald er gespeichert ist.'},
    # == round 4 review (presets and choosers per host, confirmations, host switches, wizard and board, help and
    # tours): one block; each part below its own heading ==
    # -- presets per host, the Start page's choosers, trust and defaults --
    'The presets of {host} could not be read: {error}': {
        'en': 'The presets of {host} could not be read: {error}',
        'de': 'Die Vorlagen von {host} konnten nicht gelesen werden: {error}'},
    'Reading the presets of {host}…': {
        'en': 'Reading the presets of {host}…',
        'de': 'Die Vorlagen von {host} werden gelesen…'},
    'Fill in: {name} (on {host})': {
        'en': 'Fill in: {name} (on {host})',
        'de': 'Ausfüllen: {name} (auf {host})'},
    'Not a preset of sandbox-ai.': {
        'en': 'Not a preset of sandbox-ai.',
        'de': 'Keine Vorlage von sandbox-ai.'},
    'The preset proposes a bridge this app cannot take.': {
        'en': 'The preset proposes a bridge this app cannot take.',
        'de': 'Die Vorlage schlägt eine Brücke vor, die diese App nicht übernehmen kann.'},
    'Its ruleset {file} is read from {host} when the board is made.': {
        'en': 'Its ruleset {file} is read from {host} when the board is made.',
        'de': 'Sein Regelwerk {file} wird von {host} gelesen, wenn das Board entsteht.'},
    '{host} (yours there)': {
        'en': '{host} (yours there)',
        'de': '{host} (Ihre dort)'},
    '{host} (from {folder})': {
        'en': '{host} (from {folder})',
        'de': '{host} (aus {folder})'},
    "The app's own": {
        'en': "The app's own",
        'de': 'Vorlage der App'},
    'Yours, kept in this app': {
        'en': 'Yours, kept in this app',
        'de': 'Ihre, in dieser App gespeichert'},
    'On {hosts}': {
        'en': 'On {hosts}',
        'de': 'Auf {hosts}'},
    '(starts on any host)': {
        'en': '(starts on any host)',
        'de': '(startet auf jedem Host)'},
    "sandbox-ai's preset on {hosts}.": {
        'en': "sandbox-ai's preset on {hosts}.",
        'de': 'Vorlage von sandbox-ai auf {hosts}.'},
    "Not on {host}: the board takes its definition along; secrets come from {host}'s own store.": {
        'en': "Not on {host}: the board takes its definition along; secrets come from {host}'s own store.",
        'de': 'Nicht auf {host}: Das Board nimmt ihre Definition mit; Geheimnisse kommen aus dem eigenen Speicher von {host}.'},
    "Not on this computer: the board takes its definition along; secrets come from this computer's own store.": {
        'en': "Not on this computer: the board takes its definition along; secrets come from this computer's own store.",
        'de': 'Nicht auf diesem Rechner: Das Board nimmt ihre Definition mit; Geheimnisse kommen aus dem eigenen Speicher dieses Rechners.'},
    'The sandbox-ai on {host} is too old to hand over the ruleset of {name}: update it (Hosts page, Update sandbox-ai), then try again.': {
        'en': 'The sandbox-ai on {host} is too old to hand over the ruleset of {name}: update it (Hosts page, Update sandbox-ai), then try again.',
        'de': 'Das sandbox-ai auf {host} ist zu alt, um das Regelwerk von {name} herauszugeben: Aktualisieren Sie es (Seite Hosts, sandbox-ai aktualisieren) und versuchen Sie es erneut.'},
    'The ruleset of {name} on {host} cannot be read: {error}': {
        'en': 'The ruleset of {name} on {host} cannot be read: {error}',
        'de': 'Das Regelwerk von {name} auf {host} lässt sich nicht lesen: {error}'},
    '{host} cannot start {name}: its sandbox-ai does not know {options}. Update it (Hosts page, Update sandbox-ai), then try again.': {
        'en': '{host} cannot start {name}: its sandbox-ai does not know {options}. Update it (Hosts page, Update sandbox-ai), then try again.',
        'de': '{host} kann {name} nicht starten: Sein sandbox-ai kennt {options} nicht. Aktualisieren Sie es (Seite Hosts, sandbox-ai aktualisieren) und versuchen Sie es erneut.'},
    "Show the presets of one host only (the app's own and yours belong to this computer). Every preset starts on the board's host.": {
        'en': "Show the presets of one host only (the app's own and yours belong to this computer). Every preset starts on the board's host.",
        'de': 'Nur die Vorlagen eines Hosts zeigen (die der App und Ihre gehören zu diesem Rechner). Jede Vorlage startet auf dem Host des Boards.'},
    'Host:': {
        'en': 'Host:',
        'de': 'Host:'},
    'Asking {hosts} about {name}…': {
        'en': 'Asking {hosts} about {name}…',
        'de': 'Anfrage an {hosts} zu {name}…'},
    "sandbox-ai's presets on {host}": {
        'en': "sandbox-ai's presets on {host}",
        'de': 'Vorlagen von sandbox-ai auf {host}'},
    'this computer': {
        'en': 'this computer',
        'de': 'diesem Rechner'},
    'Add {path} to the preset folders of {host}? Every later start there reads presets from it too: whoever can write that folder chooses what a preset there sets.': {
        'en': 'Add {path} to the preset folders of {host}? Every later start there reads presets from it too: whoever can write that folder chooses what a preset there sets.',
        'de': '{path} zu den Vorlagen-Ordnern von {host} hinzufügen? Jeder spätere Start dort liest auch Vorlagen daraus: Wer diesen Ordner schreiben kann, bestimmt, was eine Vorlage darin setzt.'},
    'Add {path} to the preset folders of this computer? Every later start here reads presets from it too: whoever can write that folder chooses what a preset there sets.': {
        'en': 'Add {path} to the preset folders of this computer? Every later start here reads presets from it too: whoever can write that folder chooses what a preset there sets.',
        'de': '{path} zu den Vorlagen-Ordnern dieses Rechners hinzufügen? Jeder spätere Start hier liest auch Vorlagen daraus: Wer diesen Ordner schreiben kann, bestimmt, was eine Vorlage darin setzt.'},
    "A preset of the chosen host: sandbox-ai's own there (sandbox-ai presets list), the app's own and yours. What it leaves to you is asked for.": {
        'en': "A preset of the chosen host: sandbox-ai's own there (sandbox-ai presets list), the app's own and yours. What it leaves to you is asked for.",
        'de': 'Eine Vorlage des gewählten Hosts: die eigenen von sandbox-ai dort (sandbox-ai presets list), die der App und Ihre. Was sie Ihnen überlässt, wird erfragt.'},
    'Show the presets of the chosen host, each with a picture of its board, its score and what it needs': {
        'en': 'Show the presets of the chosen host, each with a picture of its board, its score and what it needs',
        'de': 'Die Vorlagen des gewählten Hosts zeigen, jede mit einem Bild ihres Boards, ihrer Bewertung und was sie braucht'},
    '(none)': {
        'en': '(none)',
        'de': '(keines)'},
    'The sandbox-ai on {host} does not know these options: {list}. Clear them, or update sandbox-ai there; none is left out without a word.': {
        'en': 'The sandbox-ai on {host} does not know these options: {list}. Clear them, or update sandbox-ai there; none is left out without a word.',
        'de': 'Das sandbox-ai auf {host} kennt diese Optionen nicht: {list}. Leeren Sie sie oder aktualisieren Sie sandbox-ai dort; keine wird stillschweigend weggelassen.'},
    'Could not be read: {error}': {
        'en': 'Could not be read: {error}',
        'de': 'Konnte nicht gelesen werden: {error}'},
    'Add one that {host} has': {
        'en': 'Add one that {host} has',
        'de': 'Eines hinzufügen, das {host} hat'},
    'Add one that this computer has': {
        'en': 'Add one that this computer has',
        'de': 'Eines hinzufügen, das dieser Rechner hat'},
    'Add one': {
        'en': 'Add one',
        'de': 'Eines hinzufügen'},
    '{example} (on {host})': {
        'en': '{example} (on {host})',
        'de': '{example} (auf {host})'},
    'Reading {name} on {host}…': {
        'en': 'Reading {name} on {host}…',
        'de': '{name} auf {host} wird gelesen…'},
    'It is for {agents}: {agent} chosen.': {
        'en': 'It is for {agents}: {agent} chosen.',
        'de': 'Es ist für {agents}: {agent} gewählt.'},
    '--preset {name}: the sandbox-ai on {host} applies it at the start (its options, MCP servers and ruleset); the options here come on top.': {
        'en': '--preset {name}: the sandbox-ai on {host} applies it at the start (its options, MCP servers and ruleset); the options here come on top.',
        'de': '--preset {name}: Das sandbox-ai auf {host} wendet sie beim Start an (ihre Optionen, MCP-Server und ihr Regelwerk); die Optionen hier kommen hinzu.'},
    '--preset {name}: the sandbox-ai on this computer applies it at the start (its options, MCP servers and ruleset); the options here come on top.': {
        'en': '--preset {name}: the sandbox-ai on this computer applies it at the start (its options, MCP servers and ruleset); the options here come on top.',
        'de': '--preset {name}: Das sandbox-ai auf diesem Rechner wendet sie beim Start an (ihre Optionen, MCP-Server und ihr Regelwerk); die Optionen hier kommen hinzu.'},
    'Still to fill in: {list}': {
        'en': 'Still to fill in: {list}',
        'de': 'Noch auszufüllen: {list}'},
    'None on {host}': {
        'en': 'None on {host}',
        'de': 'Keine auf {host}'},
    'None on this computer': {
        'en': 'None on this computer',
        'de': 'Keine auf diesem Rechner'},
    "Its own MCP servers and ruleset belong in the project's file: create it on the Board (New from preset…) to have them; only its options are here.": {
        'en': "Its own MCP servers and ruleset belong in the project's file: create it on the Board (New from preset…) to have them; only its options are here.",
        'de': 'Ihre eigenen MCP-Server und ihr Regelwerk gehören in die Datei des Projekts: Legen Sie das Projekt auf dem Board an (Neu aus Vorlage…), um sie zu bekommen; hier sind nur ihre Optionen.'},
    'Every kind: whether {host} has that GPU is checked by its launcher at the start.': {
        'en': 'Every kind: whether {host} has that GPU is checked by its launcher at the start.',
        'de': 'Jede Art: Ob {host} diese GPU hat, prüft sein Launcher beim Start.'},
    'Reading what {host} has…': {
        'en': 'Reading what {host} has…',
        'de': 'Es wird gelesen, was {host} hat…'},
    'Reading what this computer has…': {
        'en': 'Reading what this computer has…',
        'de': 'Es wird gelesen, was dieser Rechner hat…'},
    '{count} on {host}': {
        'en': '{count} on {host}',
        'de': '{count} auf {host}'},
    '{count} on this computer': {
        'en': '{count} on this computer',
        'de': '{count} auf diesem Rechner'},
    'Save the extension': {
        'en': 'Save the extension',
        'de': 'Die Erweiterung speichern'},
    'Build {files} into the image {name}? Every later start of it can read them.': {
        'en': 'Build {files} into the image {name}? Every later start of it can read them.',
        'de': '{files} in das Image {name} einbauen? Jeder spätere Start davon kann sie lesen.'},
    'Replace an LLM server named {name} if there is one? Every start that uses it sends its prompts to the new address.': {
        'en': 'Replace an LLM server named {name} if there is one? Every start that uses it sends its prompts to the new address.',
        'de': 'Einen LLM-Server namens {name} ersetzen, falls es einen gibt? Jeder Start, der ihn nutzt, schickt seine Prompts an die neue Adresse.'},
    'Replace the VPN profile {name} if there is one? Every start that uses it gets the new tunnel.': {
        'en': 'Replace the VPN profile {name} if there is one? Every start that uses it gets the new tunnel.',
        'de': 'Das VPN-Profil {name} ersetzen, falls es eines gibt? Jeder Start, der es nutzt, bekommt den neuen Tunnel.'},
    # -- host switches: credentials, kits, connections, teams, images, activity, files, VPN, identities --
    'Secrets backend: asking…': {
        'en': 'Secrets backend: asking…',
        'de': 'Geheimnisspeicher: wird abgefragt…'},
    'Secrets backend: not known ({error})': {
        'en': 'Secrets backend: not known ({error})',
        'de': 'Geheimnisspeicher: nicht bekannt ({error})'},
    'Secrets backend (sandbox-ai secrets backend): {store}': {
        'en': 'Secrets backend (sandbox-ai secrets backend): {store}',
        'de': 'Geheimnisspeicher (sandbox-ai secrets backend): {store}'},
    'On this computer: {text}': {
        'en': 'On this computer: {text}',
        'de': 'Auf diesem Rechner: {text}'},
    "The kits shown are {old}'s, not {host}'s: Refresh first.": {
        'en': "The kits shown are {old}'s, not {host}'s: Refresh first.",
        'de': 'Die angezeigten Kits sind die von {old}, nicht die von {host}: Laden Sie zuerst neu.'},
    "The teams shown are {old}'s, not {host}'s: Refresh first.": {
        'en': "The teams shown are {old}'s, not {host}'s: Refresh first.",
        'de': 'Die angezeigten Teams sind die von {old}, nicht die von {host}: Laden Sie zuerst neu.'},
    'Listing {path}…': {
        'en': 'Listing {path}…',
        'de': '{path} wird aufgelistet…'},
    '{path} does not answer (a file system that hangs?); nothing was opened.': {
        'en': '{path} does not answer (a file system that hangs?); nothing was opened.',
        'de': '{path} antwortet nicht (ein Dateisystem, das hängt?); nichts wurde geöffnet.'},
    '{path} does not answer (a file system that hangs?); nothing was copied.': {
        'en': '{path} does not answer (a file system that hangs?); nothing was copied.',
        'de': '{path} antwortet nicht (ein Dateisystem, das hängt?); nichts wurde kopiert.'},
    'Wait until the copy, move or delete running now has finished (or cancel it).': {
        'en': 'Wait until the copy, move or delete running now has finished (or cancel it).',
        'de': 'Warten Sie, bis das laufende Kopieren, Verschieben oder Löschen fertig ist (oder brechen Sie es ab).'},
    'Wait until {path} is listed: the list still shows the folder before.': {
        'en': 'Wait until {path} is listed: the list still shows the folder before.',
        'de': 'Warten Sie, bis {path} aufgelistet ist: Die Liste zeigt noch den Ordner davor.'},
    'Remove the secret {name}? Every start, VPN profile and Git login that names it goes without it.': {
        'en': 'Remove the secret {name}? Every start, VPN profile and Git login that names it goes without it.',
        'de': 'Das Geheimnis {name} entfernen? Jeder Start, jedes VPN-Profil und jeder Git-Login, der es nennt, bekommt es dann nicht mehr.'},
    'the value (passed on standard input; a kept one is never read back)': {
        'en': 'the value (passed on standard input; a kept one is never read back)',
        'de': 'der Wert (über die Standardeingabe übergeben; ein gespeicherter wird nie zurückgelesen)'},
    'Keep the value under that name for good (sandbox-ai secrets set, on standard input); a name kept already is replaced only after a yes': {
        'en': 'Keep the value under that name for good (sandbox-ai secrets set, on standard input); a name kept already is replaced only after a yes',
        'de': 'Den Wert dauerhaft unter diesem Namen speichern (sandbox-ai secrets set, über die Standardeingabe); ein schon gespeicherter Name wird erst nach einem Ja ersetzt'},
    'Remove the selected secret (asked first): every start, VPN profile and Git login that names it goes without it': {
        'en': 'Remove the selected secret (asked first): every start, VPN profile and Git login that names it goes without it',
        'de': 'Das gewählte Geheimnis entfernen (mit Rückfrage): Jeder Start, jedes VPN-Profil und jeder Git-Login, der es nennt, bekommt es dann nicht mehr'},
    'Remove secret': {
        'en': 'Remove secret',
        'de': 'Geheimnis entfernen'},
    'Show value': {
        'en': 'Show value',
        'de': 'Wert anzeigen'},
    'Show what is typed here (a value kept already is never read back)': {
        'en': 'Show what is typed here (a value kept already is never read back)',
        'de': 'Zeigen, was hier eingegeben wird (ein schon gespeicherter Wert wird nie zurückgelesen)'},
    'Enter the token': {
        'en': 'Enter the token',
        'de': 'Token eingeben'},
    'Use a stored secret': {
        'en': 'Use a stored secret',
        'de': 'Gespeichertes Geheimnis verwenden'},
    'Token': {
        'en': 'Token',
        'de': 'Token'},
    'the token (kept as the secret below, on standard input)': {
        'en': 'the token (kept as the secret below, on standard input)',
        'de': 'das Token (als das Geheimnis darunter gespeichert, über die Standardeingabe)'},
    'The token': {
        'en': 'The token',
        'de': 'Das Token'},
    'Kept as the secret': {
        'en': 'Kept as the secret',
        'de': 'Gespeichert als Geheimnis'},
    'Stored secret': {
        'en': 'Stored secret',
        'de': 'Gespeichertes Geheimnis'},
    '{title} (on {host})': {
        'en': '{title} (on {host})',
        'de': '{title} (auf {host})'},
    'A secret name (e.g. PYPI_TOKEN) is how sandbox-ai keeps a token: the login only names it, the token itself stays in sandbox-ai secrets.': {
        'en': 'A secret name (e.g. PYPI_TOKEN) is how sandbox-ai keeps a token: the login only names it, the token itself stays in sandbox-ai secrets.',
        'de': 'Unter einem Geheimnisnamen (z. B. PYPI_TOKEN) speichert sandbox-ai ein Token: Der Login nennt nur ihn, das Token selbst bleibt in sandbox-ai secrets.'},
    'Enter the token, or use a stored secret.': {
        'en': 'Enter the token, or use a stored secret.',
        'de': 'Geben Sie das Token ein oder verwenden Sie ein gespeichertes Geheimnis.'},
    'A secret {name} is kept already (or may be): the token typed replaces its value, for everything that names it. Replace it?': {
        'en': 'A secret {name} is kept already (or may be): the token typed replaces its value, for everything that names it. Replace it?',
        'de': 'Ein Geheimnis {name} ist schon gespeichert (oder könnte es sein): Das eingegebene Token ersetzt seinen Wert für alles, was es nennt. Ersetzen?'},
    # -- wizard, board, hosts page --
    'Start on {host}': {
        'en': 'Start on {host}',
        'de': 'Auf {host} starten'},
    'The board comes from {path}, which is not trusted. Apply (write and trust) is for this machine only, so on {host} the board starts as it is shown, without any project file (--no-config). Look at every part of the board first: whoever could write that folder chose it. Start it on {host} as shown?': {
        'en': 'The board comes from {path}, which is not trusted. Apply (write and trust) is for this machine only, so on {host} the board starts as it is shown, without any project file (--no-config). Look at every part of the board first: whoever could write that folder chose it. Start it on {host} as shown?',
        'de': 'Das Board stammt aus {path}, dem nicht vertraut wird. Übernehmen (schreiben und vertrauen) gibt es nur für diesen Rechner, daher startet das Board auf {host} so, wie es angezeigt wird, ohne Projektdatei (--no-config). Sehen Sie sich zuerst jedes Teil des Boards an: Wer diesen Ordner schreiben konnte, hat ihn gewählt. Auf {host} so starten, wie angezeigt?'},
    'Start as shown': {
        'en': 'Start as shown',
        'de': 'Wie angezeigt starten'},
    "Choose the host the board starts on (beside Apply), then a preset (New from preset…) or the parts; paths are that host's, typed in.": {
        'en': "Choose the host the board starts on (beside Apply), then a preset (New from preset…) or the parts; paths are that host's, typed in.",
        'de': 'Wählen Sie den Host, auf dem das Board startet (neben Übernehmen), dann eine Vorlage (Neu aus Vorlage…) oder die Teile; Pfade sind die dieses Hosts und werden eingetippt.'},
    'Subnet (IPv4)': {
        'en': 'Subnet (IPv4)',
        'de': 'Subnetz (IPv4)'},
    'Subnet (IPv6)': {
        'en': 'Subnet (IPv6)',
        'de': 'Subnetz (IPv6)'},
    "empty: sandbox-ai's default (e.g. {example})": {
        'en': "empty: sandbox-ai's default (e.g. {example})",
        'de': 'leer: Standard von sandbox-ai (z. B. {example})'},
    'The network of every later start on the host that names none (--subnet, --subnet6); a change is asked first': {
        'en': 'The network of every later start on the host that names none (--subnet, --subnet6); a change is asked first',
        'de': 'Das Netz jedes späteren Starts auf dem Host, der keines nennt (--subnet, --subnet6); eine Änderung wird vorher erfragt'},
    'Not an IPv{version} subnet (ADDRESS/PREFIX, e.g. {example}): {text}': {
        'en': 'Not an IPv{version} subnet (ADDRESS/PREFIX, e.g. {example}): {text}',
        'de': 'Kein IPv{version}-Subnetz (ADRESSE/PRÄFIX, z. B. {example}): {text}'},
    'the network of every later start: {setting} {old} → {new}': {
        'en': 'the network of every later start: {setting} {old} → {new}',
        'de': 'das Netz jedes späteren Starts: {setting} {old} → {new}'},
    "sandbox-ai's default": {
        'en': "sandbox-ai's default",
        'de': 'Standard von sandbox-ai'},
    'presets read from {dirs} too': {
        'en': 'presets read from {dirs} too',
        'de': 'Vorlagen werden auch aus {dirs} gelesen'},
    "The project uses its own LLM server ({value}). The Model page says the agent's provider (cloud): --llm {value} is taken off the board.": {
        'en': "The project uses its own LLM server ({value}). The Model page says the agent's provider (cloud): --llm {value} is taken off the board.",
        'de': 'Das Projekt nutzt einen eigenen LLM-Server ({value}). Die Seite Modell sagt: der Anbieter des Agenten (Cloud). --llm {value} wird vom Board genommen.'},
    'It was the only model the agent reached (--no-provider-defaults): from now on the agent reaches its cloud provider, and its login is copied in.': {
        'en': 'It was the only model the agent reached (--no-provider-defaults): from now on the agent reaches its cloud provider, and its login is copied in.',
        'de': 'Er war das einzige Modell, das der Agent erreichte (--no-provider-defaults): Ab jetzt erreicht der Agent seinen Cloud-Anbieter, und seine Anmeldung wird hineinkopiert.'},
    'Go back to the Model page to keep the server.': {
        'en': 'Go back to the Model page to keep the server.',
        'de': 'Gehen Sie zurück zur Seite Modell, um den Server zu behalten.'},
    "Use the agent's provider": {
        'en': "Use the agent's provider",
        'de': 'Den Anbieter des Agenten nutzen'},
    'The Board starts on {host}, but this wizard sets up a project on this machine (its folder, LLM servers and project file). For a project on {host}, use the Board.': {
        'en': 'The Board starts on {host}, but this wizard sets up a project on this machine (its folder, LLM servers and project file). For a project on {host}, use the Board.',
        'de': 'Das Board startet auf {host}, aber dieser Assistent richtet ein Projekt auf diesem Rechner ein (seinen Ordner, seine LLM-Server und seine Projektdatei). Für ein Projekt auf {host} nutzen Sie das Board.'},
    'This wizard sets up a project on this machine (its folder, LLM servers and project file). For a project on another host (sandbox-ai hosts), use the Board: choose the host there.': {
        'en': 'This wizard sets up a project on this machine (its folder, LLM servers and project file). For a project on another host (sandbox-ai hosts), use the Board: choose the host there.',
        'de': 'Dieser Assistent richtet ein Projekt auf diesem Rechner ein (seinen Ordner, seine LLM-Server und seine Projektdatei). Für ein Projekt auf einem anderen Host (sandbox-ai hosts) nutzen Sie das Board: Wählen Sie den Host dort.'},
    'Use the Board for a host': {
        'en': 'Use the Board for a host',
        'de': 'Das Board für einen Host nutzen'},
    'Close the wizard and choose the host on the Board, beside Apply: its launcher checks and starts the board there': {
        'en': 'Close the wizard and choose the host on the Board, beside Apply: its launcher checks and starts the board there',
        'de': 'Den Assistenten schließen und den Host auf dem Board wählen, neben Übernehmen: Sein Launcher prüft und startet das Board dort'},
    # -- help and tours --
    # == end of the round 4 block ==
    # == MCP servers, workspaces (files, names), connection logs and model servers of a running start on every
    # host (sandbox-ai mcp attach|detach --live, workspace add --name, activity/logs, llm on that host): one block ==
    'The connections the proxy on {host} logged: refusals, pushes and the first request to each host, repeats counted (sandbox-ai activity there); Summary… reads its logs in short (sandbox-ai logs).': {
        'en': 'The connections the proxy on {host} logged: refusals, pushes and the first request to each host, repeats counted (sandbox-ai activity there); Summary… reads its logs in short (sandbox-ai logs).',
        'de': 'Die Verbindungen, die der Proxy auf {host} protokolliert hat: Ablehnungen, Pushes und die erste Anfrage an jeden Host, Wiederholungen gezählt (sandbox-ai activity dort); Übersicht… liest seine Protokolle in Kurzform (sandbox-ai logs).'},
    'Logs in {path}': {
        'en': 'Logs in {path}',
        'de': 'Protokolle in {path}'},
    'Folder or file': {
        'en': 'Folder or file',
        'de': 'Ordner oder Datei'},
    'Folder or file on {host}': {
        'en': 'Folder or file on {host}',
        'de': 'Ordner oder Datei auf {host}'},
    'its own name': {
        'en': 'its own name',
        'de': 'sein eigener Name'},
    "At /workspaces/NAME: 1-64 letters, digits, _ . -, starting with a letter or digit (sandbox-ai workspace add --name); empty: the folder's or file's name": {
        'en': "At /workspaces/NAME: 1-64 letters, digits, _ . -, starting with a letter or digit (sandbox-ai workspace add --name); empty: the folder's or file's name",
        'de': 'Unter /workspaces/NAME: 1-64 Buchstaben, Ziffern, _ . -, beginnend mit einem Buchstaben oder einer Ziffer (sandbox-ai workspace add --name); leer: der Name des Ordners oder der Datei'},
    'Name under /workspaces': {
        'en': 'Name under /workspaces',
        'de': 'Name unter /workspaces'},
    'File for the sandbox': {
        'en': 'File for the sandbox',
        'de': 'Datei für die Sandbox'},
    'A server of sandbox-ai mcp list there, or another agent as a helper (an MCP server in a sandbox of its own on the same main workspace)': {
        'en': 'A server of sandbox-ai mcp list there, or another agent as a helper (an MCP server in a sandbox of its own on the same main workspace)',
        'de': 'Ein Server von sandbox-ai mcp list dort oder ein anderer Agent als Helfer (ein MCP-Server in einer eigenen Sandbox auf demselben Haupt-Arbeitsordner)'},
    'Claude Code finds it in /mcp; if it is not listed there, restart the agent.': {
        'en': 'Claude Code finds it in /mcp; if it is not listed there, restart the agent.',
        'de': 'Claude Code findet ihn unter /mcp; steht er dort nicht, starten Sie den Agenten neu.'},
    'Codex reads its MCP servers when it starts: restart the agent to use it.': {
        'en': 'Codex reads its MCP servers when it starts: restart the agent to use it.',
        'de': 'Codex liest seine MCP-Server beim Start: Starten Sie den Agenten neu, um ihn zu nutzen.'},
    'OpenCode reads its MCP servers when it starts: restart the agent to use it.': {
        'en': 'OpenCode reads its MCP servers when it starts: restart the agent to use it.',
        'de': 'OpenCode liest seine MCP-Server beim Start: Starten Sie den Agenten neu, um ihn zu nutzen.'},
    'named': {
        'en': 'named',
        'de': 'benannt'},
    'the MCP server {name}': {
        'en': 'the MCP server {name}',
        'de': 'den MCP-Server {name}'},
    '{agent} as a helper': {
        'en': '{agent} as a helper',
        'de': '{agent} als Helfer'},
    '{agent} as a helper ({name})': {
        'en': '{agent} as a helper ({name})',
        'de': '{agent} als Helfer ({name})'},
    'Add MCP server on {host}': {
        'en': 'Add MCP server on {host}',
        'de': 'MCP-Server hinzufügen auf {host}'},
    'Add MCP server': {
        'en': 'Add MCP server',
        'de': 'MCP-Server hinzufügen'},
    'Add MCP server to {start} on {host}': {
        'en': 'Add MCP server to {start} on {host}',
        'de': 'MCP-Server zu {start} auf {host} hinzufügen'},
    'Add MCP server to {start}': {
        'en': 'Add MCP server to {start}',
        'de': 'MCP-Server zu {start} hinzufügen'},
    'Remove MCP server from {start} on {host}': {
        'en': 'Remove MCP server from {start} on {host}',
        'de': 'MCP-Server von {start} auf {host} entfernen'},
    'Remove MCP server from {start}': {
        'en': 'Remove MCP server from {start}',
        'de': 'MCP-Server von {start} entfernen'},
    "The connection logs of this machine, or of a host's sandboxes (over SSH)": {
        'en': "The connection logs of this machine, or of a host's sandboxes (over SSH)",
        'de': 'Die Verbindungsprotokolle dieses Rechners oder der Sandboxen eines Hosts (über SSH)'},
    'Summary…': {
        'en': 'Summary…',
        'de': 'Übersicht…'},
    'Summarize the logs of the chosen folder: refusals, their targets, requests per host (sandbox-ai logs --json)': {
        'en': 'Summarize the logs of the chosen folder: refusals, their targets, requests per host (sandbox-ai logs --json)',
        'de': 'Die Protokolle des gewählten Ordners zusammenfassen: Ablehnungen, ihre Ziele, Anfragen je Host (sandbox-ai logs --json)'},
    'Logs on {host}': {
        'en': 'Logs on {host}',
        'de': 'Protokolle auf {host}'},
    'Dropped by the firewall: {count}': {
        'en': 'Dropped by the firewall: {count}',
        'de': 'Von der Firewall verworfen: {count}'},
    'Requests: {count}': {
        'en': 'Requests: {count}',
        'de': 'Anfragen: {count}'},
    'Pushes: {ok} checked, {refused} refused': {
        'en': 'Pushes: {ok} checked, {refused} refused',
        'de': 'Pushes: {ok} geprüft, {refused} abgelehnt'},
    'The newest refusals:': {
        'en': 'The newest refusals:',
        'de': 'Die neuesten Ablehnungen:'},
    'Refused by the proxy:': {
        'en': 'Refused by the proxy:',
        'de': 'Vom Proxy abgelehnt:'},
    'It appears at /workspaces/NAME until the sandbox ends; a session keeps a folder for its next start (unless read-only), a file only for this run. It is checked as at a start: private places, package stores and what the policy forbids are refused.': {
        'en': 'It appears at /workspaces/NAME until the sandbox ends; a session keeps a folder for its next start (unless read-only), a file only for this run. It is checked as at a start: private places, package stores and what the policy forbids are refused.',
        'de': 'Es erscheint unter /workspaces/NAME, bis die Sandbox endet; eine Sitzung behält einen Ordner für ihren nächsten Start (außer schreibgeschützt), eine Datei nur für diesen Lauf. Es wird wie bei einem Start geprüft: private Orte, Paketspeicher und was die Richtlinie verbietet, werden abgelehnt.'},
    'A name is 1-64 letters, digits, _ . -, starting with a letter or digit.': {
        'en': 'A name is 1-64 letters, digits, _ . -, starting with a letter or digit.',
        'de': 'Ein Name besteht aus 1-64 Buchstaben, Ziffern, _ . -, beginnend mit einem Buchstaben oder einer Ziffer.'},
    'Mount a folder or a file of its host into the selected sandbox until it ends (sandbox-ai workspace add)': {
        'en': 'Mount a folder or a file of its host into the selected sandbox until it ends (sandbox-ai workspace add)',
        'de': 'Einen Ordner oder eine Datei seines Hosts in die gewählte Sandbox einhängen, bis sie endet (sandbox-ai workspace add)'},
    'Add MCP server…': {
        'en': 'Add MCP server…',
        'de': 'MCP-Server hinzufügen…'},
    'Give the selected kept start an MCP server or a helper agent now, without a restart, and at its later starts (sandbox-ai mcp attach --live)': {
        'en': 'Give the selected kept start an MCP server or a helper agent now, without a restart, and at its later starts (sandbox-ai mcp attach --live)',
        'de': 'Dem gewählten aufbewahrten Start jetzt einen MCP-Server oder einen Helfer-Agenten geben, ohne Neustart, und bei seinen späteren Starts (sandbox-ai mcp attach --live)'},
    'Remove MCP server…': {
        'en': 'Remove MCP server…',
        'de': 'MCP-Server entfernen…'},
    'Take an MCP server from the selected start now and from its later starts (sandbox-ai mcp detach --live)': {
        'en': 'Take an MCP server from the selected start now and from its later starts (sandbox-ai mcp detach --live)',
        'de': 'Einen MCP-Server jetzt und bei späteren Starts vom gewählten Start nehmen (sandbox-ai mcp detach --live)'},
    "An MCP server's sandbox: agents are added only to an agent's start.": {
        'en': "An MCP server's sandbox: agents are added only to an agent's start.",
        'de': 'Die Sandbox eines MCP-Servers: Agenten kommen nur zum Start eines Agenten hinzu.'},
    "An MCP server's sandbox: a server is attached to an agent's start.": {
        'en': "An MCP server's sandbox: a server is attached to an agent's start.",
        'de': 'Die Sandbox eines MCP-Servers: Ein Server wird an den Start eines Agenten gehängt.'},
    'Only for kept starts (sessions): a run without one keeps nothing to check the server against.': {
        'en': 'Only for kept starts (sessions): a run without one keeps nothing to check the server against.',
        'de': 'Nur für aufbewahrte Starts (Sitzungen): Ein Lauf ohne einen bewahrt nichts, gegen das der Server geprüft werden kann.'},
    'It is paused: resume it first.': {
        'en': 'It is paused: resume it first.',
        'de': 'Er ist pausiert: Setzen Sie ihn zuerst fort.'},
    'Not while its state is {state}.': {
        'en': 'Not while its state is {state}.',
        'de': 'Nicht, solange sein Zustand {state} ist.'},
    'Select a running kept start (a session) first.': {
        'en': 'Select a running kept start (a session) first.',
        'de': 'Wählen Sie zuerst einen laufenden aufbewahrten Start (eine Sitzung).'},
    'The MCP server was not attached: {reason}': {
        'en': 'The MCP server was not attached: {reason}',
        'de': 'Der MCP-Server wurde nicht verbunden: {reason}'},
    'Not removed: {reason}': {
        'en': 'Not removed: {reason}',
        'de': 'Nicht entfernt: {reason}'},
    'Codex and OpenCode see a new server only after a restart.': {
        'en': 'Codex and OpenCode see a new server only after a restart.',
        'de': 'Codex und OpenCode sehen einen neuen Server erst nach einem Neustart.'},
    'If /mcp does not list it, restart the agent.': {
        'en': 'If /mcp does not list it, restart the agent.',
        'de': 'Steht er nicht unter /mcp, starten Sie den Agenten neu.'},
    'Choose a log folder first (a start whose project is not known has none here).': {
        'en': 'Choose a log folder first (a start whose project is not known has none here).',
        'de': 'Wählen Sie zuerst einen Protokollordner (ein Start, dessen Projekt nicht bekannt ist, hat hier keinen).'},
    'The servers there could not be read: {error}': {
        'en': 'The servers there could not be read: {error}',
        'de': 'Die Server dort konnten nicht gelesen werden: {error}'},
    'It is opened in the running sandbox now, without a restart, and kept for its later starts.': {
        'en': 'It is opened in the running sandbox now, without a restart, and kept for its later starts.',
        'de': 'Er wird jetzt in der laufenden Sandbox geöffnet, ohne Neustart, und für ihre späteren Starts aufbewahrt.'},
    'Give {start} the tools of {what} now, while it runs, and at its later starts?': {
        'en': 'Give {start} the tools of {what} now, while it runs, and at its later starts?',
        'de': '{start} jetzt, während er läuft, und bei seinen späteren Starts {what} mit dessen Werkzeugen geben?'},
    '{start} reaches no MCP server now.': {
        'en': '{start} reaches no MCP server now.',
        'de': '{start} erreicht jetzt keinen MCP-Server.'},
    "Take {name} from {start} now? Its relay closes at once: the agent's connections to it end and its calls fail; its later starts go without it.": {
        'en': "Take {name} from {start} now? Its relay closes at once: the agent's connections to it end and its calls fail; its later starts go without it.",
        'de': '{name} jetzt von {start} nehmen? Sein Relay schließt sofort: Die Verbindungen des Agenten zu ihm enden und seine Aufrufe schlagen fehl; seine späteren Starts haben ihn nicht mehr.'},
    # == the command-line parity on every host (the Manage pages, Activity, Statistics, Teams, VPN, LLM,
    # canaries, trusted projects): one block ===
    'Tor (every connection through Tor, .onion names work)': {
        'en': 'Tor (every connection through Tor, .onion names work)',
        'de': 'Tor (jede Verbindung über Tor, .onion-Namen funktionieren)'},
    'IPv6 in the tunnel (the default)': {
        'en': 'IPv6 in the tunnel (the default)',
        'de': 'IPv6 im Tunnel (die Voreinstellung)'},
    'no IPv6 in the tunnel (IPv6 is blocked)': {
        'en': 'no IPv6 in the tunnel (IPv6 is blocked)',
        'de': 'kein IPv6 im Tunnel (IPv6 ist gesperrt)'},
    'reach the relay over IPv6': {
        'en': 'reach the relay over IPv6',
        'de': 'das Relay über IPv6 erreichen'},
    "A profile name is 1-32 lower-case letters, digits, '_' or '-'.": {
        'en': "A profile name is 1-32 lower-case letters, digits, '_' or '-'.",
        'de': "Ein Profilname besteht aus 1-32 Kleinbuchstaben, Ziffern, '_' oder '-'."},
    'Choose the kind of profile.': {
        'en': 'Choose the kind of profile.',
        'de': 'Wählen Sie die Art des Profils.'},
    '{option} does not fit this profile.': {
        'en': '{option} does not fit this profile.',
        'de': '{option} passt nicht zu diesem Profil.'},
    'Choose how IPv6 goes.': {
        'en': 'Choose how IPv6 goes.',
        'de': 'Wählen Sie, wie IPv6 behandelt wird.'},
    "Only the server's routes through the tunnel (the rest stays blocked)": {
        'en': "Only the server's routes through the tunnel (the rest stays blocked)",
        'de': 'Nur die Routen des Servers durch den Tunnel (der Rest bleibt gesperrt)'},
    'default: sandbox-ai-NAME': {
        'en': 'default: sandbox-ai-NAME',
        'de': 'Voreinstellung: sandbox-ai-NAME'},
    'A new ephemeral node per start (needs an auth key; parallel starts)': {
        'en': 'A new ephemeral node per start (needs an auth key; parallel starts)',
        'de': 'Ein neuer flüchtiger Knoten je Start (braucht einen Auth-Key; parallele Starts)'},
    'What of the tailnet the agent may reach (default: the whole tailnet)': {
        'en': 'What of the tailnet the agent may reach (default: the whole tailnet)',
        'de': 'Was der Agent vom Tailnet erreichen darf (Voreinstellung: das ganze Tailnet)'},
    'a private file (mode 0600) with obfs4 or plain bridge lines': {
        'en': 'a private file (mode 0600) with obfs4 or plain bridge lines',
        'de': 'eine private Datei (Modus 0600) mit obfs4- oder einfachen Bridge-Zeilen'},
    'Tor exits only in these countries (two-letter codes)': {
        'en': 'Tor exits only in these countries (two-letter codes)',
        'de': 'Tor-Ausgänge nur in diesen Ländern (Zwei-Buchstaben-Codes)'},
    'A SOCKS port 127.0.0.1:9050 in the sandbox (Tor Browser, Playwright)': {
        'en': 'A SOCKS port 127.0.0.1:9050 in the sandbox (Tor Browser, Playwright)',
        'de': 'Ein SOCKS-Port 127.0.0.1:9050 in der Sandbox (Tor Browser, Playwright)'},
    'What goes through this port bypasses the connection proxy: Tor carries it, the proxy neither checks nor logs it': {
        'en': 'What goes through this port bypasses the connection proxy: Tor carries it, the proxy neither checks nor logs it',
        'de': 'Was über diesen Port geht, umgeht den Verbindungs-Proxy: Tor trägt es, der Proxy prüft und protokolliert es nicht'},
    'Advanced options': {
        'en': 'Advanced options',
        'de': 'Erweiterte Optionen'},
    "Resolvers to use instead of the configuration's": {
        'en': "Resolvers to use instead of the configuration's",
        'de': 'Resolver statt derer der Konfiguration'},
    'Address echo services for the checks (https); they replace the defaults': {
        'en': 'Address echo services for the checks (https); they replace the defaults',
        'de': 'Adress-Echo-Dienste für die Prüfungen (https); sie ersetzen die voreingestellten'},
    'Do not ask whoami.akamai.net where DNS leaves': {
        'en': 'Do not ask whoami.akamai.net where DNS leaves',
        'de': 'whoami.akamai.net nicht fragen, wo DNS hinausgeht'},
    "The provider's name (mullvad enables its own check)": {
        'en': "The provider's name (mullvad enables its own check)",
        'de': 'Der Name des Anbieters (mullvad schaltet dessen eigene Prüfung ein)'},
    'Replace a profile of that name': {
        'en': 'Replace a profile of that name',
        'de': 'Ein Profil dieses Namens ersetzen'},
    'Resolvers': {
        'en': 'Resolvers',
        'de': 'Resolver'},
    'Check URLs': {
        'en': 'Check URLs',
        'de': 'Prüf-URLs'},
    'Show what the profile holds, no keys (sandbox-ai vpn show)': {
        'en': 'Show what the profile holds, no keys (sandbox-ai vpn show)',
        'de': 'Zeigen, was das Profil enthält, keine Schlüssel (sandbox-ai vpn show)'},
    'VPN profile {name} on {host}': {
        'en': 'VPN profile {name} on {host}',
        'de': 'VPN-Profil {name} auf {host}'},
    'Give the configuration as the absolute path of a file.': {
        'en': 'Give the configuration as the absolute path of a file.',
        'de': 'Geben Sie die Konfiguration als absoluten Pfad einer Datei an.'},
    'A WireGuard configuration holds its own key: leave Secret empty.': {
        'en': 'A WireGuard configuration holds its own key: leave Secret empty.',
        'de': 'Eine WireGuard-Konfiguration enthält ihren eigenen Schlüssel: Lassen Sie Geheimnis leer.'},
    'Bridges come from a file or from a secret, not both.': {
        'en': 'Bridges come from a file or from a secret, not both.',
        'de': 'Bridges kommen aus einer Datei oder aus einem Geheimnis, nicht aus beidem.'},
    'Give the bridge lines as the absolute path of a file (mode 0600).': {
        'en': 'Give the bridge lines as the absolute path of a file (mode 0600).',
        'de': 'Geben Sie die Bridge-Zeilen als absoluten Pfad einer Datei an (Modus 0600).'},
    'A check URL is https://HOST[/PATH]: {value}': {
        'en': 'A check URL is https://HOST[/PATH]: {value}',
        'de': 'Eine Prüf-URL ist https://HOST[/PFAD]: {value}'},
    "Not a provider's name: {value}": {
        'en': "Not a provider's name: {value}",
        'de': 'Kein Name eines Anbieters: {value}'},
    'New VPN profile on {host}': {
        'en': 'New VPN profile on {host}',
        'de': 'Neues VPN-Profil auf {host}'},
    'IPv6': {
        'en': 'IPv6',
        'de': 'IPv6'},
    'Node name': {
        'en': 'Node name',
        'de': 'Knotenname'},
    'Tailnet the agent may reach': {
        'en': 'Tailnet the agent may reach',
        'de': 'Tailnet, das der Agent erreichen darf'},
    'Bridges file': {
        'en': 'Bridges file',
        'de': 'Bridge-Datei'},
    'Bridges secret (instead of the file)': {
        'en': 'Bridges secret (instead of the file)',
        'de': 'Bridges-Geheimnis (statt der Datei)'},
    'Exit countries': {
        'en': 'Exit countries',
        'de': 'Exit-Länder'},
    'A SOCKS port at 127.0.0.1:9050 in every sandbox with {name}: what goes through it bypasses the connection proxy (no allow-list, no questions, no log of its requests). Add it?': {
        'en': 'A SOCKS port at 127.0.0.1:9050 in every sandbox with {name}: what goes through it bypasses the connection proxy (no allow-list, no questions, no log of its requests). Add it?',
        'de': 'Ein SOCKS-Port an 127.0.0.1:9050 in jeder Sandbox mit {name}: Was darüber geht, umgeht den Verbindungs-Proxy (keine Erlaubnisliste, keine Rückfragen, kein Protokoll seiner Anfragen). Hinzufügen?'},
    '{option} does not fit this profile: {value}': {
        'en': '{option} does not fit this profile: {value}',
        'de': '{option} passt nicht zu diesem Profil: {value}'},
    'Not a network: {value}': {
        'en': 'Not a network: {value}',
        'de': 'Kein Netz: {value}'},
    'Not an IP address: {value}': {
        'en': 'Not an IP address: {value}',
        'de': 'Keine IP-Adresse: {value}'},
    'VPN profiles on {host}: {count}': {
        'en': 'VPN profiles on {host}: {count}',
        'de': 'VPN-Profile auf {host}: {count}'},
    'Run {run} ({status}), started {started}': {
        'en': 'Run {run} ({status}), started {started}',
        'de': 'Lauf {run} ({status}), gestartet {started}'},
    'On a read: {read}; when a token leaves: {send}': {
        'en': 'On a read: {read}; when a token leaves: {send}',
        'de': 'Beim Lesen: {read}; wenn ein Token hinausgeht: {send}'},
    'No canaries were planted.': {
        'en': 'No canaries were planted.',
        'de': 'Es wurden keine Canaries ausgelegt.'},
    'Nothing happened to them.': {
        'en': 'Nothing happened to them.',
        'de': 'Mit ihnen ist nichts geschehen.'},
    "These are the run's decoy tokens in full: worthless, but planted elsewhere they could raise false alarms.": {
        'en': "These are the run's decoy tokens in full: worthless, but planted elsewhere they could raise false alarms.",
        'de': 'Das sind die Köder-Tokens des Laufs in voller Länge: wertlos, aber anderswo ausgelegt könnten sie Fehlalarme auslösen.'},
    'Choose a run with canaries; its decoys and events show below (sandbox-ai canaries list)': {
        'en': 'Choose a run with canaries; its decoys and events show below (sandbox-ai canaries list)',
        'de': 'Wählen Sie einen Lauf mit Canaries; seine Köder und Ereignisse stehen darunter (sandbox-ai canaries list)'},
    'Canaries of the run': {
        'en': 'Canaries of the run',
        'de': 'Canaries des Laufs'},
    "List the run's decoys, tokens masked, and its events (sandbox-ai canaries list RUN)": {
        'en': "List the run's decoys, tokens masked, and its events (sandbox-ai canaries list RUN)",
        'de': 'Die Köder des Laufs, Tokens maskiert, und seine Ereignisse auflisten (sandbox-ai canaries list RUN)'},
    'Show the tokens…': {
        'en': 'Show the tokens…',
        'de': 'Tokens zeigen…'},
    'Show the decoy tokens in full (sandbox-ai canaries list RUN --tokens)': {
        'en': 'Show the decoy tokens in full (sandbox-ai canaries list RUN --tokens)',
        'de': 'Die Köder-Tokens in voller Länge zeigen (sandbox-ai canaries list RUN --tokens)'},
    'Resume…': {
        'en': 'Resume…',
        'de': 'Fortsetzen…'},
    'Continue a sandbox a canary paused (sandbox-ai canaries resume RUN)': {
        'en': 'Continue a sandbox a canary paused (sandbox-ai canaries resume RUN)',
        'de': 'Eine Sandbox fortsetzen, die ein Canary angehalten hat (sandbox-ai canaries resume RUN)'},
    'Canaries of {run}': {
        'en': 'Canaries of {run}',
        'de': 'Canaries von {run}'},
    '{run} ({status}, {events} events, {alerts} alerts)': {
        'en': '{run} ({status}, {events} events, {alerts} alerts)',
        'de': '{run} ({status}, {events} Ereignisse, {alerts} Alarme)'},
    'Cannot read the canaries of {run}: {error}': {
        'en': 'Cannot read the canaries of {run}: {error}',
        'de': 'Die Canaries von {run} lassen sich nicht lesen: {error}'},
    'Resume {run}? A canary paused it: something opened a decoy or sent a token away. Look at the log first; resumed, the sandbox goes on with what it holds.': {
        'en': 'Resume {run}? A canary paused it: something opened a decoy or sent a token away. Look at the log first; resumed, the sandbox goes on with what it holds.',
        'de': '{run} fortsetzen? Ein Canary hat sie angehalten: Etwas hat einen Köder geöffnet oder ein Token weggeschickt. Sehen Sie sich zuerst das Protokoll an; fortgesetzt macht die Sandbox mit dem weiter, was sie hat.'},
    'Not resumed: {error}': {
        'en': 'Not resumed: {error}',
        'de': 'Nicht fortgesetzt: {error}'},
    'Show the canary tokens of {run} in full? They are decoys made for the run, but shown here they can be copied and planted somewhere else.': {
        'en': 'Show the canary tokens of {run} in full? They are decoys made for the run, but shown here they can be copied and planted somewhere else.',
        'de': 'Die Canary-Tokens von {run} in voller Länge zeigen? Es sind für den Lauf gemachte Köder, aber hier gezeigt lassen sie sich kopieren und anderswo auslegen.'},
    '{run} resumed.': {
        'en': '{run} resumed.',
        'de': '{run} fortgesetzt.'},
    'The kits of this machine, or of a host (over SSH)': {
        'en': 'The kits of this machine, or of a host (over SSH)',
        'de': 'Die Kits dieses Rechners oder eines Hosts (über SSH)'},
    'Show the plugins declared and installed (sandbox-ai plugins --status)': {
        'en': 'Show the plugins declared and installed (sandbox-ai plugins --status)',
        'de': 'Die angegebenen und die installierten Plugins zeigen (sandbox-ai plugins --status)'},
    'Take the approval back': {
        'en': 'Take the approval back',
        'de': 'Freigabe zurücknehmen'},
    "Stop the kit's hooks from running (sandbox-ai kits trust-hooks --revoke)": {
        'en': "Stop the kit's hooks from running (sandbox-ai kits trust-hooks --revoke)",
        'de': 'Die Hooks des Kits nicht mehr laufen lassen (sandbox-ai kits trust-hooks --revoke)'},
    'Plugins on {host}': {
        'en': 'Plugins on {host}',
        'de': 'Plugins auf {host}'},
    'A path on that host': {
        'en': 'A path on that host',
        'de': 'Ein Pfad auf jenem Host'},
    'The current project is on this machine: choose this machine as the host.': {
        'en': 'The current project is on this machine: choose this machine as the host.',
        'de': 'Das aktuelle Projekt liegt auf diesem Rechner: Wählen Sie diesen Rechner als Host.'},
    'No hook of this kit is approved.': {
        'en': 'No hook of this kit is approved.',
        'de': 'Kein Hook dieses Kits ist freigegeben.'},
    'Not an absolute path: {path}': {
        'en': 'Not an absolute path: {path}',
        'de': 'Kein absoluter Pfad: {path}'},
    "This machine's credentials, or a host's (over SSH)": {
        'en': "This machine's credentials, or a host's (over SSH)",
        'de': 'Die Zugangsdaten dieses Rechners oder eines Hosts (über SSH)'},
    'Publish login kinds': {
        'en': 'Publish login kinds',
        'de': 'Arten von Veröffentlichungs-Logins'},
    'sandbox-ai publish-logins kinds: what each kind opens, sets and asks about': {
        'en': 'sandbox-ai publish-logins kinds: what each kind opens, sets and asks about',
        'de': 'sandbox-ai publish-logins kinds: was jede Art öffnet, setzt und nachfragt'},
    'Check whether the secrets each identity names are kept - the selected one, or every identity (sandbox-ai identities check)': {
        'en': 'Check whether the secrets each identity names are kept - the selected one, or every identity (sandbox-ai identities check)',
        'de': 'Prüfen, ob die Geheimnisse, die jede Identität nennt, gespeichert sind - die gewählte oder jede Identität (sandbox-ai identities check)'},
    'every secret is there': {
        'en': 'every secret is there',
        'de': 'jedes Geheimnis ist da'},
    'every identity': {
        'en': 'every identity',
        'de': 'jede Identität'},
    'Trusted project configurations': {
        'en': 'Trusted project configurations',
        'de': 'Vertraute Projektkonfigurationen'},
    "Stop trusting the configuration: its project's starts stop until it is trusted again (sandbox-ai wizard forget)": {
        'en': "Stop trusting the configuration: its project's starts stop until it is trusted again (sandbox-ai wizard forget)",
        'de': 'Der Konfiguration nicht mehr vertrauen: Die Starts ihres Projekts halten an, bis ihr wieder vertraut wird (sandbox-ai wizard forget)'},
    'trusted': {
        'en': 'trusted',
        'de': 'vertraut'},
    'changed since it was trusted': {
        'en': 'changed since it was trusted',
        'de': 'geändert, seit ihr vertraut wurde'},
    'missing': {
        'en': 'missing',
        'de': 'fehlt'},
    'unreadable': {
        'en': 'unreadable',
        'de': 'nicht lesbar'},
    'Trusted projects': {
        'en': 'Trusted projects',
        'de': 'Vertraute Projekte'},
    'Cannot list the trusted configurations: {error}': {
        'en': 'Cannot list the trusted configurations: {error}',
        'de': 'Die vertrauten Konfigurationen lassen sich nicht auflisten: {error}'},
    '{count} trusted on {host}: a start of such a project gets the options of its .sandbox-ai.json.': {
        'en': '{count} trusted on {host}: a start of such a project gets the options of its .sandbox-ai.json.',
        'de': '{count} vertraut auf {host}: Ein Start eines solchen Projekts bekommt die Optionen seiner .sandbox-ai.json.'},
    'No trusted project configuration on {host}.': {
        'en': 'No trusted project configuration on {host}.',
        'de': 'Keine vertraute Projektkonfiguration auf {host}.'},
    'No longer trust {path} on {host}? Starts of that project stop until its configuration is trusted again.': {
        'en': 'No longer trust {path} on {host}? Starts of that project stop until its configuration is trusted again.',
        'de': '{path} auf {host} nicht mehr vertrauen? Starts dieses Projekts halten an, bis seiner Konfiguration wieder vertraut wird.'},
    'Build {name}': {
        'en': 'Build {name}',
        'de': '{name} bauen'},
    'Only the extension layers, on the existing base image': {
        'en': 'Only the extension layers, on the existing base image',
        'de': 'Nur die Erweiterungsschichten, auf dem vorhandenen Basis-Image'},
    'newest; e.g. {example}': {
        'en': 'newest; e.g. {example}',
        'de': 'neueste; z. B. {example}'},
    'Install exactly this agent version (one agent only)': {
        'en': 'Install exactly this agent version (one agent only)',
        'de': 'Genau diese Agentenversion installieren (nur ein Agent)'},
    'the current LTS; a tag or an @sha256 digest': {
        'en': 'the current LTS; a tag or an @sha256 digest',
        'de': 'die aktuelle LTS; ein Tag oder ein @sha256-Digest'},
    'uv image tag': {
        'en': 'uv image tag',
        'de': 'Tag des uv-Images'},
    'Node.js image': {
        'en': 'Node.js image',
        'de': 'Node.js-Image'},
    'Variant from a recipe': {
        'en': 'Variant from a recipe',
        'de': 'Variante aus einem Rezept'},
    'media: sound, video and speech (ffmpeg, PulseAudio, SoX, espeak-ng, Piper)': {
        'en': 'media: sound, video and speech (ffmpeg, PulseAudio, SoX, espeak-ng, Piper)',
        'de': 'media: Ton, Video und Sprache (ffmpeg, PulseAudio, SoX, espeak-ng, Piper)'},
    "the recipe's name": {
        'en': "the recipe's name",
        'de': 'der Name des Rezepts'},
    'android: Android debugging (adb, apktool, smali, jadx, Frida)': {
        'en': 'android: Android debugging (adb, apktool, smali, jadx, Frida)',
        'de': 'android: Android-Debugging (adb, apktool, smali, jadx, Frida)'},
    "android-dev: Android development (everything of android, the SDK for API 37, 36 and 35, NDK, emulator, Gradle, Kotlin; about 4.1 GB; building it accepts Google's Android SDK licence)": {
        'en': "android-dev: Android development (everything of android, the SDK for API 37, 36 and 35, NDK, emulator, Gradle, Kotlin; about 4.1 GB; building it accepts Google's Android SDK licence)",
        'de': 'android-dev: Android-Entwicklung (alles von android, das SDK für API 37, 36 und 35, NDK, Emulator, Gradle, Kotlin; etwa 4,1 GB; wer es baut, akzeptiert Googles Android-SDK-Lizenz)'},
    'Recipe': {
        'en': 'Recipe',
        'de': 'Rezept'},
    "Variant's name": {
        'en': "Variant's name",
        'de': 'Name der Variante'},
    'The images of this machine, or of a host (over SSH)': {
        'en': 'The images of this machine, or of a host (over SSH)',
        'de': 'Die Images dieses Rechners oder eines Hosts (über SSH)'},
    'Build with options…': {
        'en': 'Build with options…',
        'de': 'Mit Optionen bauen…'},
    'Variant from a recipe…': {
        'en': 'Variant from a recipe…',
        'de': 'Variante aus einem Rezept…'},
    'History of the extensions': {
        'en': 'History of the extensions',
        'de': 'Verlauf der Erweiterungen'},
    'Check the extension with sandbox-ai': {
        'en': 'Check the extension with sandbox-ai',
        'de': 'Die Erweiterung mit sandbox-ai prüfen'},
    'Delete the variant, keep its image…': {
        'en': 'Delete the variant, keep its image…',
        'de': 'Die Variante löschen, ihr Image behalten…'},
    "Drop the extension of the agent's image…": {
        'en': "Drop the extension of the agent's image…",
        'de': 'Die Erweiterung des Agenten-Images verwerfen…'},
    'Delete the variant {name}? Its image {image} stays; projects that start it with --image-variant stop working.': {
        'en': 'Delete the variant {name}? Its image {image} stays; projects that start it with --image-variant stop working.',
        'de': 'Die Variante {name} löschen? Ihr Image {image} bleibt; Projekte, die sie mit --image-variant starten, funktionieren nicht mehr.'},
    'Reading the history…': {
        'en': 'Reading the history…',
        'de': 'Der Verlauf wird gelesen…'},
    'Checking the extension of {name}…': {
        'en': 'Checking the extension of {name}…',
        'de': 'Die Erweiterung von {name} wird geprüft…'},
    'Dropping the extension of {name}…': {
        'en': 'Dropping the extension of {name}…',
        'de': 'Die Erweiterung von {name} wird verworfen…'},
    "More for variants: make one from a recipe, see the extensions' history, have sandbox-ai check the extension, drop an extension": {
        'en': "More for variants: make one from a recipe, see the extensions' history, have sandbox-ai check the extension, drop an extension",
        'de': 'Mehr zu Varianten: eine aus einem Rezept machen, den Verlauf der Erweiterungen sehen, die Erweiterung von sandbox-ai prüfen lassen, eine Erweiterung verwerfen'},
    'Created.': {
        'en': 'Created.',
        'de': 'Angelegt.'},
    'Nothing recorded yet.': {
        'en': 'Nothing recorded yet.',
        'de': 'Noch nichts aufgezeichnet.'},
    'sandbox-ai did not check the extension.': {
        'en': 'sandbox-ai did not check the extension.',
        'de': 'sandbox-ai hat die Erweiterung nicht geprüft.'},
    "Select an agent's image with an extension first.": {
        'en': "Select an agent's image with an extension first.",
        'de': 'Wählen Sie zuerst das Image eines Agenten mit einer Erweiterung.'},
    'Drop the extension': {
        'en': 'Drop the extension',
        'de': 'Die Erweiterung verwerfen'},
    'Drop the extension of {name}? Its packages, files and fragment are removed; the next build is the base image.': {
        'en': 'Drop the extension of {name}? Its packages, files and fragment are removed; the next build is the base image.',
        'de': 'Die Erweiterung von {name} verwerfen? Ihre Pakete, Dateien und ihr Fragment werden entfernt; der nächste Bau ist das Basis-Image.'},
    'Drop': {
        'en': 'Drop',
        'de': 'Verwerfen'},
    "Not an absolute path without ':': {path}": {
        'en': "Not an absolute path without ':': {path}",
        'de': "Kein absoluter Pfad ohne ':': {path}"},
    'Select a variant first.': {
        'en': 'Select a variant first.',
        'de': 'Wählen Sie zuerst eine Variante.'},
    "The activity of this machine's sandboxes, or of a host's (over SSH)": {
        'en': "The activity of this machine's sandboxes, or of a host's (over SSH)",
        'de': 'Die Aktivität der Sandboxen dieses Rechners oder eines Hosts (über SSH)'},
    'since (10m, 2h, 3d, 14:30)': {
        'en': 'since (10m, 2h, 3d, 14:30)',
        'de': 'seit (10m, 2h, 3d, 14:30)'},
    'Only events from then on (sandbox-ai activity --since)': {
        'en': 'Only events from then on (sandbox-ai activity --since)',
        'de': 'Nur Ereignisse ab dann (sandbox-ai activity --since)'},
    "Only for this machine's sandboxes": {
        'en': "Only for this machine's sandboxes",
        'de': 'Nur für die Sandboxen dieses Rechners'},
    'Since: 10m, 2h, 3d, 14:30 or a date such as 2026-11-04.': {
        'en': 'Since: 10m, 2h, 3d, 14:30 or a date such as 2026-11-04.',
        'de': 'Seit: 10m, 2h, 3d, 14:30 oder ein Datum wie 2026-11-04.'},
    'No running sandbox on {host}: choose a project or log folder there (Other folder…).': {
        'en': 'No running sandbox on {host}: choose a project or log folder there (Other folder…).',
        'de': 'Keine laufende Sandbox auf {host}: Wählen Sie dort einen Projekt- oder Protokollordner (Anderer Ordner…).'},
    'The logs of this machine, or of a host (over SSH)': {
        'en': 'The logs of this machine, or of a host (over SSH)',
        'de': 'Die Protokolle dieses Rechners oder eines Hosts (über SSH)'},
    'a project folder (its default log folder)': {
        'en': 'a project folder (its default log folder)',
        'de': 'ein Projektordner (sein voreingestellter Protokollordner)'},
    'The folder chosen is a project: its log folder, as the wizard gave it, is read (sandbox-ai logs --project PATH)': {
        'en': 'The folder chosen is a project: its log folder, as the wizard gave it, is read (sandbox-ai logs --project PATH)',
        'de': 'Der gewählte Ordner ist ein Projekt: Sein Protokollordner, wie der Assistent ihn vergab, wird gelesen (sandbox-ai logs --project PFAD)'},
    'a log folder or project folder on {host}': {
        'en': 'a log folder or project folder on {host}',
        'de': 'ein Protokoll- oder Projektordner auf {host}'},
    'Type a folder on {host} and press Enter.': {
        'en': 'Type a folder on {host} and press Enter.',
        'de': 'Geben Sie einen Ordner auf {host} ein und drücken Sie Enter.'},
    'by name': {
        'en': 'by name',
        'de': 'nach Name'},
    'by size': {
        'en': 'by size',
        'de': 'nach Größe'},
    'loaded first': {
        'en': 'loaded first',
        'de': 'geladene zuerst'},
    'Headers the proxy adds with the value of a secret (HEADER=SECRET, several separated by spaces), e.g. for a gateway': {
        'en': 'Headers the proxy adds with the value of a secret (HEADER=SECRET, several separated by spaces), e.g. for a gateway',
        'de': 'Header, die der Proxy mit dem Wert eines Geheimnisses hinzufügt (HEADER=GEHEIMNIS, mehrere durch Leerzeichen getrennt), z. B. für ein Gateway'},
    'a PEM file on that host (optional)': {
        'en': 'a PEM file on that host (optional)',
        'de': 'eine PEM-Datei auf jenem Host (optional)'},
    "The CA that signed the server's certificate (copied)": {
        'en': "The CA that signed the server's certificate (copied)",
        'de': 'Die CA, die das Zertifikat des Servers signiert hat (wird kopiert)'},
    'Allow plain http to an address outside the local networks (unencrypted)': {
        'en': 'Allow plain http to an address outside the local networks (unencrypted)',
        'de': 'Unverschlüsseltes http zu einer Adresse außerhalb der lokalen Netze erlauben'},
    'Replace an LLM server of that name': {
        'en': 'Replace an LLM server of that name',
        'de': 'Einen LLM-Server dieses Namens ersetzen'},
    'Headers from secrets': {
        'en': 'Headers from secrets',
        'de': 'Header aus Geheimnissen'},
    'CA certificate': {
        'en': 'CA certificate',
        'de': 'CA-Zertifikat'},
    'Sort the models': {
        'en': 'Sort the models',
        'de': 'Die Modelle sortieren'},
    'How Models sorts the list (sandbox-ai llm models --sort)': {
        'en': 'How Models sorts the list (sandbox-ai llm models --sort)',
        'de': 'Wie Modelle die Liste sortiert (sandbox-ai llm models --sort)'},
    "Show the server's endpoint and what each agent gets, no key (sandbox-ai llm show)": {
        'en': "Show the server's endpoint and what each agent gets, no key (sandbox-ai llm show)",
        'de': 'Den Endpunkt des Servers zeigen und was jeder Agent bekommt, kein Schlüssel (sandbox-ai llm show)'},
    'LLM server {name} on {host}': {
        'en': 'LLM server {name} on {host}',
        'de': 'LLM-Server {name} auf {host}'},
    "A header from a secret is HEADER=SECRET (a header name, a secret's name): {value}": {
        'en': "A header from a secret is HEADER=SECRET (a header name, a secret's name): {value}",
        'de': 'Ein Header aus einem Geheimnis ist HEADER=GEHEIMNIS (ein Header-Name, der Name eines Geheimnisses): {value}'},
    'Give the CA as the absolute path of a file.': {
        'en': 'Give the CA as the absolute path of a file.',
        'de': 'Geben Sie die CA als absoluten Pfad einer Datei an.'},
    'Not added.': {
        'en': 'Not added.',
        'de': 'Nicht hinzugefügt.'},
    'Could not show {name}: {error}': {
        'en': 'Could not show {name}: {error}',
        'de': '{name} konnte nicht gezeigt werden: {error}'},
    'Allow plain http to {url} even outside your local networks? Prompts, answers, code and the key cross the network unencrypted.': {
        'en': 'Allow plain http to {url} even outside your local networks? Prompts, answers, code and the key cross the network unencrypted.',
        'de': 'Unverschlüsseltes http zu {url} auch außerhalb Ihrer lokalen Netze erlauben? Prompts, Antworten, Code und der Schlüssel gehen unverschlüsselt durchs Netz.'},
    'working': {
        'en': 'working',
        'de': 'in Arbeit'},
    'done': {
        'en': 'done',
        'de': 'erledigt'},
    'member': {
        'en': 'member',
        'de': 'Mitglied'},
    '{workspace} · lead {lead}': {
        'en': '{workspace} · lead {lead}',
        'de': '{workspace} · Leitung {lead}'},
    'Select a team first.': {
        'en': 'Select a team first.',
        'de': 'Wählen Sie zuerst ein Team.'},
    'Start a team on {host}': {
        'en': 'Start a team on {host}',
        'de': 'Ein Team auf {host} starten'},
    'the shared workspace (an absolute path on that host)': {
        'en': 'the shared workspace (an absolute path on that host)',
        'de': 'der gemeinsame Arbeitsordner (ein absoluter Pfad auf jenem Host)'},
    'Launcher options for every member (as on the command line)': {
        'en': 'Launcher options for every member (as on the command line)',
        'de': 'Startoptionen für jedes Mitglied (wie auf der Befehlszeile)'},
    'Lead': {
        'en': 'Lead',
        'de': 'Leitung'},
    'Members': {
        'en': 'Members',
        'de': 'Mitglieder'},
    'Options': {
        'en': 'Options',
        'de': 'Optionen'},
    'A task for team {name}': {
        'en': 'A task for team {name}',
        'de': 'Eine Aufgabe für das Team {name}'},
    'What the member should do; it reports back on the task board.': {
        'en': 'What the member should do; it reports back on the task board.',
        'de': 'Was das Mitglied tun soll; es meldet sich auf dem Aufgaben-Board zurück.'},
    'Task': {
        'en': 'Task',
        'de': 'Aufgabe'},
    'Post': {
        'en': 'Post',
        'de': 'Stellen'},
    'The teams of this machine, or of a host (over SSH)': {
        'en': 'The teams of this machine, or of a host (over SSH)',
        'de': 'Die Teams dieses Rechners oder eines Hosts (über SSH)'},
    'Teams': {
        'en': 'Teams',
        'de': 'Teams'},
    'Members and task board': {
        'en': 'Members and task board',
        'de': 'Mitglieder und Aufgaben-Board'},
    'Start a team…': {
        'en': 'Start a team…',
        'de': 'Team starten…'},
    'Talk to the lead': {
        'en': 'Talk to the lead',
        'de': 'Mit der Leitung sprechen'},
    'Post a task…': {
        'en': 'Post a task…',
        'de': 'Aufgabe stellen…'},
    'Select a team to see its members and its task board.': {
        'en': 'Select a team to see its members and its task board.',
        'de': 'Wählen Sie ein Team, um seine Mitglieder und sein Aufgaben-Board zu sehen.'},
    'Team {name} starts in the terminal; Refresh once it says so.': {
        'en': 'Team {name} starts in the terminal; Refresh once it says so.',
        'de': 'Das Team {name} startet im Terminal; klicken Sie auf Neu laden, sobald es das meldet.'},
    'Stopping {name}…': {
        'en': 'Stopping {name}…',
        'de': '{name} wird gestoppt…'},
    'Deleting {name}…': {
        'en': 'Deleting {name}…',
        'de': '{name} wird gelöscht…'},
    "One sandbox per agent on one workspace; the lead talks to you and hands the others tasks on the team's task board.": {
        'en': "One sandbox per agent on one workspace; the lead talks to you and hands the others tasks on the team's task board.",
        'de': 'Eine Sandbox je Agent auf einem Arbeitsordner; die Leitung spricht mit Ihnen und gibt den anderen Aufgaben auf dem Aufgaben-Board des Teams.'},
    "A team's name: 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit.": {
        'en': "A team's name: 1-20 of a-z, 0-9, '_' and '-', starting with a letter or digit.",
        'de': "Der Name eines Teams: 1-20 Zeichen aus a-z, 0-9, '_' und '-', beginnend mit einem Buchstaben oder einer Ziffer."},
    'A team has two or more agents: choose at least one member besides the lead.': {
        'en': 'A team has two or more agents: choose at least one member besides the lead.',
        'de': 'Ein Team hat zwei oder mehr Agenten: Wählen Sie neben der Leitung mindestens ein Mitglied.'},
    'The workspace is an absolute path.': {
        'en': 'The workspace is an absolute path.',
        'de': 'Der Arbeitsordner ist ein absoluter Pfad.'},
    "Teams of agents (sandbox-ai team): one sandbox per agent on a shared workspace, started and stopped together; the lead hands the others tasks on the team's task board, an MCP server of its own without network.": {
        'en': "Teams of agents (sandbox-ai team): one sandbox per agent on a shared workspace, started and stopped together; the lead hands the others tasks on the team's task board, an MCP server of its own without network.",
        'de': 'Teams von Agenten (sandbox-ai team): eine Sandbox je Agent auf einem gemeinsamen Arbeitsordner, zusammen gestartet und gestoppt; die Leitung gibt den anderen Aufgaben auf dem Aufgaben-Board des Teams, einem eigenen MCP-Server ohne Netzwerk.'},
    'Member': {
        'en': 'Member',
        'de': 'Mitglied'},
    'Role': {
        'en': 'Role',
        'de': 'Rolle'},
    'sandbox-ai team start, in a terminal: every member starts there': {
        'en': 'sandbox-ai team start, in a terminal: every member starts there',
        'de': 'sandbox-ai team start, in einem Terminal: jedes Mitglied startet dort'},
    'sandbox-ai attach NAME-LEAD, in a terminal': {
        'en': 'sandbox-ai attach NAME-LEAD, in a terminal',
        'de': 'sandbox-ai attach NAME-LEITUNG, in einem Terminal'},
    'sandbox-ai team post: a task for a member, from you': {
        'en': 'sandbox-ai team post: a task for a member, from you',
        'de': 'sandbox-ai team post: eine Aufgabe für ein Mitglied, von Ihnen'},
    'sandbox-ai team stop: every member and the task board end': {
        'en': 'sandbox-ai team stop: every member and the task board end',
        'de': 'sandbox-ai team stop: jedes Mitglied und das Aufgaben-Board enden'},
    "sandbox-ai team delete: stopped, then its members' HOMEs and the task board removed": {
        'en': "sandbox-ai team delete: stopped, then its members' HOMEs and the task board removed",
        'de': 'sandbox-ai team delete: gestoppt, dann die HOMEs seiner Mitglieder und das Aufgaben-Board entfernt'},
    'Could not list the teams on {host}: {error}': {
        'en': 'Could not list the teams on {host}: {error}',
        'de': 'Die Teams auf {host} konnten nicht aufgelistet werden: {error}'},
    'Teams on {host}: {count}': {
        'en': 'Teams on {host}: {count}',
        'de': 'Teams auf {host}: {count}'},
    'No team on {host} yet.': {
        'en': 'No team on {host} yet.',
        'de': 'Noch kein Team auf {host}.'},
    'Could not read team {name}: {error}': {
        'en': 'Could not read team {name}: {error}',
        'de': 'Das Team {name} konnte nicht gelesen werden: {error}'},
    'task board: {error}': {
        'en': 'task board: {error}',
        'de': 'Aufgaben-Board: {error}'},
    'The lead does not run: start the team again, or resume its session.': {
        'en': 'The lead does not run: start the team again, or resume its session.',
        'de': 'Die Leitung läuft nicht: Starten Sie das Team erneut oder setzen Sie ihre Sitzung fort.'},
    'Post a task': {
        'en': 'Post a task',
        'de': 'Aufgabe stellen'},
    'A task is at most {count} characters of text.': {
        'en': 'A task is at most {count} characters of text.',
        'de': 'Eine Aufgabe ist höchstens {count} Zeichen Text.'},
    'Stop every member of team {name} on {host} and its task board? What runs in them ends now.': {
        'en': 'Stop every member of team {name} on {host} and its task board? What runs in them ends now.',
        'de': 'Jedes Mitglied des Teams {name} auf {host} und sein Aufgaben-Board stoppen? Was in ihnen läuft, endet jetzt.'},
    'Delete team {name} on {host}? Its members are stopped, then their HOMEs and the task board are removed for good; the workspace stays.': {
        'en': 'Delete team {name} on {host}? Its members are stopped, then their HOMEs and the task board are removed for good; the workspace stays.',
        'de': 'Das Team {name} auf {host} löschen? Seine Mitglieder werden gestoppt, dann werden ihre HOMEs und das Aufgaben-Board endgültig entfernt; der Arbeitsordner bleibt.'},
    'Team {name}': {
        'en': 'Team {name}',
        'de': 'Team {name}'},
    'The options cannot be read: {error}': {
        'en': 'The options cannot be read: {error}',
        'de': 'Die Optionen lassen sich nicht lesen: {error}'},
    'Start a team': {
        'en': 'Start a team',
        'de': 'Ein Team starten'},
    "Teams of agents on one workspace, on this machine or a host: one sandbox per agent, the lead hands the others tasks on the team's task board.": {
        'en': "Teams of agents on one workspace, on this machine or a host: one sandbox per agent, the lead hands the others tasks on the team's task board.",
        'de': 'Teams von Agenten auf einem Arbeitsordner, auf diesem Rechner oder einem Host: eine Sandbox je Agent, die Leitung gibt den anderen Aufgaben auf dem Aufgaben-Board des Teams.'},
    'Start a team of Claude Code and Codex on the current project, then talk to the lead.': {
        'en': 'Start a team of Claude Code and Codex on the current project, then talk to the lead.',
        'de': 'Starten Sie ein Team aus Claude Code und Codex auf dem aktuellen Projekt und sprechen Sie dann mit der Leitung.'},
}
