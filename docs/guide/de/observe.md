# Protokolle, Aktivität und Datenschutz

[English](../observe.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Was Sie von einem Lauf sehen (Protokolle, Aktivität, Berichte), Zeitpläne, Telemetrie und die Datenschutzprüfung vor einem Push.

**Auf dieser Seite**

- [Egress- und Dateizugriffs-Logs](#egress--und-dateizugriffs-logs)
  - [Die eigenen Logs eines Starts](#die-eigenen-logs-eines-starts)
- [Aktivität der Agenten](#aktivität-der-agenten)
- [Telemetrie der Agenten](#telemetrie-der-agenten)
- [Datenschutzprüfung vor dem Veröffentlichen](#datenschutzprüfung-vor-dem-veröffentlichen)
  - [Was der Agent über eine API veröffentlicht](#was-der-agent-über-eine-api-veröffentlicht)
  - [Die Vorprüfung des Agenten](#die-vorprüfung-des-agenten)
- [Berichte](#berichte)
- [Geplante Läufe](#geplante-läufe)

**Auf einen Blick**

- **Protokolle:** `--log-dir DIR` schreibt JSON-Zeilen für jedes verworfene Ziel (`egress-denied.jsonl`), jeden Prozess (`processes.jsonl`) und jede Dateiänderung (`files.jsonl`) ([Egress- und Dateizugriffs-Logs](#egress--und-dateizugriffs-logs)).
- **Aktivität:** Prompts, Tool-Aufrufe, Dateien und Netzwerk je Lauf ([Aktivität der Agenten](#aktivität-der-agenten)); `sandbox-ai report` schreibt einen Bericht als Markdown, HTML oder PDF ([Berichte](#berichte)).
- **Datenschutzprüfung:** jedes `git push` und jede Veröffentlichung wird auf Geheimnisse und private Daten geprüft, bevor der Server sie sieht ([Datenschutzprüfung](#datenschutzprüfung-vor-dem-veröffentlichen)).
- **Telemetrie** der Agenten ist immer aus ([Telemetrie](#telemetrie-der-agenten)); `sandbox-ai schedule` startet einen Agenten nach Zeitplan oder Auslöser ([Geplante Läufe](#geplante-läufe)).

## Egress- und Dateizugriffs-Logs

`--log-dir VERZ` (Modus `0700`, außerhalb der Workspaces) schreibt JSON-Zeilen
(das `connections-*.jsonl` des Proxys beschreibt
[Verbindungs-Proxy](network.md#verbindungs-proxy); ohne `--log-dir` landen es und das
Egress-Log in `~/.local/state/sandbox-ai/logs/PROJEKT-HASH`, Dateizugriffe
werden dann nicht protokolliert):

- `egress-denied.jsonl`: jedes verworfene Ziel (Adresse, TCP/UDP, Port; erstes
  Auftreten) und jede Auflösung eines nicht erlaubten Namens. Mit Logging gehen
  Anfragen an einen Stub auf `127.0.0.1:53` in der Sandbox, der den Namen
  protokolliert und NXDOMAIN antwortet.
- `processes.jsonl`: jeder Prozess, der in der Sandbox auftaucht, mit PID,
  Elternprozess und Kommandozeile (zweimal pro Sekunde abgefragt, sehr kurze
  Prozesse können fehlen). Geschrieben, sobald ein Log-Verzeichnis benutzt
  wird, auch das Standardverzeichnis. Mit [`redact_activity`](#schwärzung-der-einträge)
  an werden Kommandozeilen wörtlich für jede `--env`- und `--secret-env`-Variable
  und die Canary-Token maskiert und geschwärzt wie das
  Verbindungs-Log (Token-Formate, Passwörter in URLs, Optionen wie
  `--token`/`--password`); aus bleiben sie, wie der Prozess sie hatte; während des Laufs bei 128 MiB rotiert
  ([Speicherplatz](sessions.md#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc)).
- `files.jsonl`: `write`, `create`, `delete`, `move-from`, `move-to` je Datei
  in den Workspaces, `/root`, `/tmp` und allen Mounts (inotify; dieselbe Aktion
  auf einem Pfad innerhalb von 30 Sekunden nur einmal; bei 128 MiB rotiert).
  Lesezugriffe werden summiert: ein Eintrag je Ordner und 30 Sekunden
  (`{"action": "read", "folder", "reads", "files", "names"}` - die ersten fünf
  Namen); sie waren 99 % des Logs. `sandbox-ai defaults set file_reads files`
  protokolliert wie bisher jede gelesene Datei, `off` keine. inotify liefert keine Prozess-ID;
  Lesezugriffe auf `/usr` und `/etc` werden nicht erfasst. Watches zählen gegen
  `fs.inotify.max_user_watches` des Host-Benutzers; ist das Limit erschöpft,
  wird ein Fehler protokolliert.
- `tools.jsonl`: jeder Aufruf eines eigenen Werkzeugs des Agenten mit seiner
  Entscheidung, wenn Regelwerke Regeln dafür haben ([Regelwerke](approvals.md#regelwerke));
  bei 128 MiB rotiert.

Die Sammler laufen im Supervisor außerhalb von Firejail; das Verzeichnis ist
für den Agenten ausgeblendet. Mit echtem DNS (`--dns`) werden Namen aufgelöst
und erscheinen nicht mehr als verweigerte Anfragen. Die wachsenden Logs werden
während eines Laufs rotiert und komprimiert, und `sandbox-ai gc` komprimiert die beendeter Läufe
([Speicherplatz](sessions.md#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc)). `activity.jsonl` enthält die Zeitleiste dessen, was die Agenten
taten (siehe [Aktivität der Agenten](#aktivität-der-agenten)).

**Wer abgewiesen wurde.** Jeder Eintrag im Verbindungslog, jede abgewiesene
Namensauflösung und jedes Paket, das die Firewall verworfen hat, nennt den
Prozess dahinter:

- `process`: `pid`, wie der Supervisor der Sandbox sie sieht, und `ns_pid`,
  wie die eigenen Werkzeuge des Agenten sie zeigen, `comm`, `argv` (höchstens
  32 Argumente und 2.000 Zeichen, geschwärzt wie in `processes.jsonl`),
  `exe`, `cwd`, `uid`, `parents` (die Namen von bis zu vier Vorfahren, etwa
  `bash`, `claude`, `tmux: server`) und `start`, die Startzeit, die den
  Prozess von einem späteren mit derselben PID unterscheidet.
- `sandbox`: der Lauf, der Agent, das Backend, die Rolle (`agent`, oder
  `mcp-server` für die Sandbox eines MCP-Servers) und, falls vorhanden, Pod
  oder Sitzung.

**Was gesendet wurde.** Eine abgewiesene Verbindung hält auch fest, was der
Client geschickt hat: den Servernamen (`sni`) und `alpn` eines TLS-ClientHello,
oder `request_line` und `http_host` bei unverschlüsseltem HTTP. Eine
abgewiesene HTTP-Anfrage hält ihre Header fest (die Anmeldungen nur mit eingeschalteter Schwärzung maskiert). `--log-debug` (oder `"log_debug": true` in der Projektdatei)
ergänzt mehr: die Bodies abgewiesener Anfragen bis zur Body-Grenze, die
TLS-Versionen, die Zahl der Cipher und die Erweiterungen des ClientHello, und
für den Prozess die ganze Kette seiner Vorfahren mit ihren Befehlszeilen und
die Sockets, die er hält. Die Schwärzung gilt auch im Debug-Modus.

Das MCP-Gateway hält den aufrufenden Prozess nur fest, wo sein Relay auf dem
Host läuft, wie bei Image-Servern aus dem Katalog: Der Kernel nennt den Prozess
am anderen Ende des Sockets (`SO_PEERCRED`). Ein Relay in der eigenen Sandbox
eines Servers sieht keinen Prozess einer anderen Sandbox, und welche
Agenten-Sandbox sich verbunden hat, ist dort nicht bekannt.

`sandbox-ai logs` (Standard: das Log-Verzeichnis des Wizards für das aktuelle
Projekt) zählt blockierte Ziele und Dateiereignisse und schlägt für jedes
blockierte Ziel die Option vor, die es freigeben würde: ein Host-Set für
bekannte Hosts, `--profile frontier` für Modell-APIs, `--allow-host` für
andere Namen, `--allow-tcp IP:PORT`, `--allow-host-port` für den Loopback
dieses Hosts oder `--allow-net IP`. Jeder Vorschlag erweitert die Sandbox, also
vorher prüfen. Namen und Pfade stammen vom Agenten: Sie werden mit allen
Steuerzeichen escaped angezeigt, und ein Name, der kein gültiger Hostname ist,
bekommt keinen Vorschlag.

Außerdem fasst er zusammen, was das Verbindungs-Log und `processes.jsonl`
festgehalten haben: HTTP-Anfragen je Host, geprüfte und abgewiesene Pushes,
Aufrufe von Modell-APIs mit der gemeldeten Token-Nutzung (Antworten im Stil
von Anthropic und OpenAI, gestreamt oder nicht), welche Anmelde-Header an
welchen Host gingen (nur Namen; die Werte sind im Log geschwärzt),
abgewiesene Verbindungen, die gestarteten Programme und die Tool-Aufrufe der
mit `sandbox-ai mcp` gestarteten MCP-Server (aus deren `mcp-calls.jsonl`, mit der
Zahl der nicht ohne Weiteres erlaubten). Am Ende stehen die neuesten
Abweisungen: was, warum, der Prozess und seine Befehlszeile, die Sandbox und
was der Client gesendet hat.

Eine Verbindung, die die Sandbox erlaubt hat, die der Host aber nicht
herstellen konnte - ihr Ziel hat sie abgelehnt, nicht geantwortet, sie
zurückgesetzt oder war vom Host aus nicht erreichbar -, ist keine Abweisung:
der Proxy hält fest, wie sie scheiterte (`"failure"`: refused, timed out,
reset, unreachable; `"errno"`: `ECONNREFUSED` ...), und die festgelegten Namen
der Adresse im Lauf (`"names"`), und `sandbox-ai logs`, die Aktivität, der
Bericht und die Seite Verbindungen der App sagen „did not answer from the host
(connection refused: ECONNREFUSED) - not refused by the sandbox“, die Adresse
als `18.190.81.45:443 (upload.pypi.org)`. Die Ursache liegt dann im Netz des
Hosts (seine Firewall, das Routing, das Ziel selbst), nicht in einer Regel der
Sandbox. Ein Eintrag von vor 0.2.5 wird an seinem Fehler `connect: ...`
genauso erkannt.

### Schwärzung der Einträge

- Standardmäßig behalten die Einträge genau, was der Agent gesendet und
  empfangen hat: das Verbindungs-Log, das LLM-Verkehrs-Log, die MCP-Aufrufe,
  `processes.jsonl` und die Aktivitätszeitleiste zeigen eine Anfrage an eine
  Modell-API, wie sie gesendet wurde - auch eine `session_id`, eine `signature`
  oder ein als Zeichenkette gegebenes `max_tokens` -, und die Header
  `Authorization`, `Cookie` und `Set-Cookie` und jedes Token in einem Body, wie
  sie sind (vor 0.2.77 waren die Anmelde-Header auch dann maskiert). **Die Logs
  enthalten dann Zugangsdaten im Klartext.** Es sind Ihre eigenen Dateien auf
  dem Host, vor der Sandbox verborgen (die Firejail des Agenten sperrt den
  Log-Ordner); schalten Sie die Schwärzung ein, wenn das zu viel ist.
- `sandbox-ai defaults set redact_activity true` schwärzt sie: Token-Formen,
  Werte unter Schlüsselnamen wie `api_key`, `session_id`, `signature` oder
  `cookie` und Anmelde-Header werden zu `[redacted]`. In der App: Einstellungen,
  *Aktivitätseinträge schwärzen*; in der Weboberfläche: Standardwerte. Für einen
  Start: `--redact-activity`, oder `--no-redact-activity` gegen Ihren Standard.
  Die App gibt ihre Einstellung an einen Start auf einem anderen Host weiter.
- Schwärzung aus heißt: **nichts** wird maskiert, in keinem Eintrag (seit 0.2.78
  auch nicht in Zeitleiste und Prozess-Log), auch nicht die
  Schlüssel und Token, die der Proxy einsetzt (`--llm`, `--api-key`,
  `--publish`, Git-Anmeldungen - die Upstream-Ansicht zeigt sie, wie sie
  hinausgingen), die Geheimnisse des Starts (`--secret-env`, Git-Token, geheime
  MCP-Variablen, während des Laufs gegebene Anmeldungen), vom Geheimnis-Wächter
  gefundene Token und die Canary-Token - im Verbindungs-Log, im LLM-Verkehr, in
  den MCP-Aufrufen (auch ihren Fehlertexten und dem Eintrag der Hooks), in der
  Aktivitätszeitleiste (die Ereignisse einer Shell der Sitzung, eines Browsers oder
  einer Brücke folgen der Einstellung des Laufs), in `processes.jsonl`, beim
  Prozess hinter einer Verbindung und im Canary-Log. Mit
  Schwärzung werden sie in jeder Form maskiert, die der Geheimnis-Wächter sucht.
  Die eigene Fehlerausgabe eines MCP-Servers (`supervisor.log`) bleibt maskiert.
- Eine Änderung gilt ab dem nächsten Start. Bereits geschriebene Einträge
  bleiben, wie sie waren; wer die Schwärzung einschaltet, verbirgt ab dann
  mehr, wer sie ausschaltet, zeigt ab dann mehr. Nie ein Eintrag, daher in jedem
  Fall geschwärzt: Fragen und Freigabetexte (auch die Kommandozeile des fragenden
  Prozesses), Safeguard-Warnungen, Benachrichtigungen, das eigene Log des
  Launchers, Fehlermeldungen, `sandbox-ai report` (ein Export, den Sie
  weitergeben können) und was dem Agenten gesagt wird.
- Die App (Aktivität, Verbindungen, LLM-Verkehr), die Weboberfläche und die
  Kommandozeile zeigen die Einträge, wie sie gespeichert sind.

### Die Antwort des Servers und der TLS-Proxy

- Das Verbindungs-Log hält jede Antwort neben ihrer Anfrage: Statuszeile,
  Header und Body, gzip und deflate entpackt (`br` und `zstd`, wo Python ein
  Modul dafür hat; sonst wie empfangen, base64), die Größe auf der Leitung
  bleibt. Ein Body wird bis **512 KiB** behalten (`response_body_limit`, in
  KiB, 1 bis 65536); ein längerer wird abgeschnitten und sagt das
  (`"truncated"`, `"limit"`), seine Größe bleibt. Binäre Bodys werden ebenso
  weit behalten; **Bilder, Videos und Audio** nur mit
  `sandbox-ai defaults set response_media true` - sonst enthält der Eintrag
  ihren Typ, ihre Größe, SHA-256 und warum (erkannt am `Content-Type` und an den
  ersten Bytes). Ein Stream wird behalten, während er vorbeiläuft, nie
  aufgehalten; die gleichzeitig behaltenen Antworten sind begrenzt.
- Die Seite Verbindungen der App zeigt die Anfrage, das Fenster **Antwort**
  (Status, Header, Body: JSON eingerückt, Ereignisströme als Ereignisse,
  Binäres als Hexdump; Suche, Kopieren, *Inhalt speichern unter...*; das
  Kästchen *Antwort* blendet es aus) und mit `tls_debug` das Fenster
  **TLS-Proxy**. Kommandozeile: `sandbox-ai logs VERZ --connections --response`;
  die Weboberfläche: Logs, *Anfragen und Antworten*.
- `sandbox-ai defaults set tls_debug true` (standardmäßig aus; ab dem nächsten
  Start) fügt jedem Eintrag `tls_proxy` hinzu: was der Proxy mit dem Server und
  dem Agenten ausgehandelt hat (Version, Cipher, ALPN, die Zertifikatskette und
  wie sie geprüft wurde), seine Entscheidungen, was er an der Anfrage geändert
  hat, die Zeiten (der Proxy löst keine Namen auf: `dns_ms` ist null) und die
  genaue Antwort, wo der Proxy dem Agenten selbst antwortete (ein 403, ein 402,
  ein Reset); `--proxy` zeigt sie.

### Eine Anfrage, wie der Agent sie gesendet hat

Ein Eintrag des Verbindungs-Logs hält die Anfrage, wie sie weiterging: den Body
nach den eigenen Schritten des Proxys (die Sampling-Parameter des
`--llm`-Servers, das `stream_options.include_usage` des Budgets, das
`usage.include` von OpenRouter, die Eingriffe des Schleifenschutzes), die
eigenen Header des Agenten (ein Platzhalter-Schlüssel; der Schlüssel, den der
Proxy einsetzte, steht nur bei ausgeschalteter Schwärzung im Eintrag) und die
eigenen Felder von sandbox-ai (Lauf, Regel, Urteil,
Zeiten, ...). Er hält auch den kleinsten Unterschied, den der Proxy anwendete -
`request.changes` für den Body, `request.header_changes` für die Header, die
`changes` des LLM-Verkehrs-Logs (der Wert einer Anmeldung ist mit Schwärzung
`[redacted]`). Drei Ansichten:

- **Wie aufgezeichnet:** der Eintrag, wie geschrieben.
- **Wie der Agent ihn sandte:** die eigene Anfrage des Agenten - seine Header
  und sein Body, alle Änderungen des Proxys zurückgenommen - und keines der
  eigenen Felder von sandbox-ai.
- **Wie nach oben weitergeleitet:** der Body, der weiterging, mit den
  Änderungen des Proxys benannt (`proxy_changes`, `proxy_headers`).

Die Seiten Verbindungen (mit *Geparst* an) und LLM-Verkehr der App haben dafür das
Feld *Anfrage zeigen* (die Wahl bleibt für den nächsten Start); auf der Kommandozeile:
`sandbox-ai logs VERZ --connections [--as-sent | --upstream | --response | --proxy] [-n N]`
und `sandbox-ai llm traffic ... --as-sent | --upstream`. Was der Proxy
einsetzt, wird gezeigt, wie es hinausging (maskiert nur mit Schwärzung); ein Eintrag aus der Zeit vor 0.2.76 hält keine
Änderungen, und seine Ansicht sagt es.

### Die Ansicht wie auf der Leitung, Suche und Kopieren als

Seit 0.2.84 werden jede Anfrage und ihre Antwort standardmäßig so gezeigt, wie
sie über die Leitung gingen - auf der Seite Verbindungen der App, unter *Anfragen
und Antworten* der Weboberfläche und mit `sandbox-ai logs VERZ --connections`:

- Die Anfragezeile, die Header in der Reihenfolge und Schreibweise, in der der
  Proxy sie an den Server schrieb (mit seinen eigenen Änderungen), Doppelte
  erhalten, der Inhalt wie gesendet mit seiner Chunk-Rahmung; die Antwort
  ebenso, `100 Continue`-Köpfe zuerst. *Alles* (vorgegeben), *Header* oder
  *Inhalt* (`--part all|headers|body`).
- Die Zugangsdaten, die der Proxy einsetzt (`--api-key`, Git-Logins), sind im
  Leitungseintrag Sternchen gleicher Länge, was auch immer `redact_activity`
  sagt; mit ihm an lesen die geheimen Header `[redacted]`.
- Nicht Byte für Byte, und es wird gesagt: ein am Limit des Logs gekürzter
  Inhalt, einer, den das Log aus gzip oder deflate entpackt hält (entpackt
  gezeigt), Text mit Bytes, die kein UTF-8 sind, eine Antwort, die das
  Modell-Relay umschrieb, ein Eintrag vor 0.2.84 (aus dem geparsten Eintrag
  nachgebaut: Reihenfolge und Schreibweise wie geparst). Binärer Inhalt ist ein
  Hexdump mit seiner Größe.
- *Geparst* (App, Web; `--parsed`, `--as-sent`, `--upstream`): stattdessen die
  eigene Darstellung von sandbox-ai, als Ihre Wahl gemerkt. `--wire`: die
  Leitungsansicht als JSON-Zeilen.

**Suche und Filter:** Die Suche findet einen Text in der ganzen Nachricht von
Anfrage und Antwort (ohne Groß-/Kleinschreibung; auf Wunsch regulärer Ausdruck
und mit Groß-/Kleinschreibung), markiert ihn in den Fenstern („in dieser
Anfrage: 1 von 3“, die gefundenen Anfragen), springt über die Anfragen (Weiter,
F3, Umschalt+F3) und engt mit *nur Treffer* die Tabelle ein. Die Filterleiste:
ein Text (jedes Wort in der Zeile; `-wort` oder `!wort` blendet aus,
`*.example.org` und `host:NAME` sind Hosts), Ergebnis (erlaubt, abgewiesen,
gefragt, durch pentest-all durchgelassen, Fehler, *Probleme*: jede rote und
gelbe Zeile), Methode (auch das Protokoll einer Verbindung), Status (`404`,
`4xx`, `none`), Art (HTTP, Verbindungen, TCP-Mitschnitte, UDP, DNS); *Weitere
Filter*: Protokoll, Inhaltstyp, Größe (`10k-2M`, `>10k`) und Zeit
(`10:15-11:00`, eine Uhrzeit ab dem Beginn des Protokolls, auch nach
Mitternacht). Die aktiven Filter stehen als Chips über der Tabelle (× entfernt
einen, *Filter zurücksetzen* alle), mit „N von M gezeigt“. Strg+F: die Suche,
Strg+L: der Filter, Esc leert ein Feld. Über Starts hinweg gemerkt.
`sandbox-ai logs VERZ --connections --grep TEXT [--regex] [--case] [--host H]
[--method M] [--status S] [--outcome O] [--kind K] [--content-type T]
[--size BEREICH] [--time BEREICH]` (`-n` zählt, was durchkam).

**Als curl-Befehl, Python-Skript, Ruby-Skript kopieren** (Rechtsklick, *Kopieren
als...* im Anfrage-Fenster, die Knöpfe im Web, `sandbox-ai logs VERZ
--connections --as curl|python|ruby [--id ID]`; die Id `VERBINDUNG.N` steht in
der `===`-Zeile): die Anfrage, wie sie über die Leitung ging, fertig zum
Ausführen - direkt ans Ziel, nicht durch die Sandbox (der erste Kommentar sagt
es).

- curl: eine Zeile, jedes Byte des Inhalts erhalten (`printf` in
  `--data-binary @-`), `--http1.1`, die eigenen Header von curl abgeschaltet,
  `--compressed` nur, wo die Anfrage es verlangte, `--insecure` nur, wo auch
  der Proxy den Server nicht prüfte. Python: `http.client`, Reihenfolge,
  Schreibweise und Doppelte erhalten. Ruby: die Bytes der Anfrage, wie sie
  waren, auf den Socket geschrieben (Net::HTTP würde die Namen ändern), die
  Antwort mit `Net::HTTPResponse` gelesen.
- Ein gechunkter Inhalt wird am Stück mit seiner `Content-Length` gesendet; ein
  gekürzter so weit, wie er gehalten ist, seine Länge passend gemacht - beides
  in einem Kommentar gesagt.
- Die Zugangsdaten, die der Proxy einsetzte, bleiben Sternchen; ein Kommentar
  nennt jeden Header zum Ausfüllen. Ein echtes Geheimnis kommt nie in die
  Zwischenablage.
- *Als Hex-Dump kopieren* (`--as hex`): die Bytes der Anfrage als Offset, Hex
  und ASCII.

### Verbindungen, die kein HTTP sind

Seit 0.2.84 zeichnet der Proxy auf, was er weiterleitet, ohne es als HTTP zu
lesen - Datenbanken (PostgreSQL, MySQL/MariaDB, MSSQL, Redis, MongoDB), LDAP,
SMB, FTP, SMTP, POP3, IMAP, SSH, beliebiges TCP - einfach, in TLS, das er mit
der Sitzungs-CA öffnete, und was bei ausgeschalteter Parse-Sicherheit roh
durchgeht. Was erlaubt ist, ändert sich nicht.

- **Beide Richtungen, Wechsel für Wechsel**, mit der Zeit jedes Wechsels: die
  vorgegebene Ansicht (Seite Verbindungen der App, *Anfragen und Antworten* im
  Web, `sandbox-ai logs VERZ --connections`), Text wie er ist, alles andere als
  Hexdump. *Geparst* (auf Wunsch): ein leichtes Lesen - Abfragen von
  PostgreSQL, MySQL und MSSQL, Redis-Befehle, die Zeilen der Mail- und
  FTP-Protokolle, MongoDB-Befehle.
- **Benannt** (`protocol`): an den ersten Bytes, sonst am Port (das wird
  gesagt). Filter: *Protokoll* in App und Web, `--protocol postgres,redis`; die
  Suche liest die aufgezeichneten Bytes mit.
- **Als Python-Skript kopieren** (ein Socket-Skript, das die Bytes des Clients
  noch einmal sendet, TLS, wo der Proxy es öffnete) oder **als Hex-Dump**:
  Rechtsklick, die Knöpfe im Web, `--as python|hex --id ID`.
- **Gehalten**: die ersten 256 KiB je Richtung und Verbindung (`sandbox-ai
  defaults set tcp_capture_limit KIB`, 0 bis 65536; `0` zeichnet nichts auf; ab
  dem nächsten Start), darüber gekürzt, und es wird gesagt. Die Bytes liegen in
  `capture-ZEIT-RUN.bin` neben dem Verbindungslog des Laufs (1 GiB je Lauf,
  1 GiB solcher Dateien je Log-Ordner; `sandbox-ai gc` entfernt sie mit ihrem
  Lauf).
- Was sandbox-ai selbst einsetzte (ein `--llm`-Schlüssel, ein Git-Login), ist
  dort immer Sternchen gleicher Länge; mit `redact_activity` an auch seine
  Muster.
- Nicht aufgezeichnet: eine ungeöffnet durchgereichte Verbindung
  (`--no-inspect`: nur ihre verschlüsselten Bytes gingen vorbei).

### UDP-Flüsse

Die Flüsse des UDP-Relays (`--allow-udp`, siehe [UDP-Ziele](network.md#udp-ziele)) sind eigene Einträge (`event`
`udp`): der Client, das Paar, was er sprach (`protocol`: an den ersten Bytes, sonst am Port), Datagramme und Bytes je
Richtung und jedes Datagramm, wie es ging (`chunks`: Richtung, Millisekunden seit Beginn des Flusses, seine Bytes).
Ein langer Fluss wird in Teilen aufgezeichnet (alle 30 s oder nach einer Sekunde Ruhe).

- **Die vorgegebene Ansicht**: jedes Datagramm mit wer wann wie viele Bytes schickte, dann ein Hex-Dump (Offset,
  Hex, ASCII); *Geparst* (auf Wunsch) liest SNMP - Version, Community oder v3-Benutzer, PDU, Request-ID, die OIDs und
  ihre Werte - und DNS - ID, Frage, Antworten.
- **Suche und Filter** wie für jede Verbindung: die Suche liest die Datagramme und was *Geparst* sagt (eine
  Community, eine OID, einen DNS-Namen); `--host`, `--outcome`, die Größen- und Zeitfilter gelten.
- **Als Python-Skript kopieren** (ein Socket-Skript, das die Datagramme des Clients noch einmal in ihrer Reihenfolge
  an das Ziel schickt und jede Antwort ausgibt) oder **als Hex-Dump**: Rechtsklick, die Knöpfe im Web, `--as
  python|hex --id ID`.
- **Gehalten**: die ersten 256 KiB je Richtung und Fluss (die Einstellung `tcp_capture_limit`); ein Datagramm darüber
  wird gezählt, eines an der Grenze teilweise gehalten - beides wird gesagt. Ein ICMP-Fehler auf das Datagramm des
  Relays (ein geschlossener Port) wird vermerkt.
- **Wer es schickte**: der Agent oder ARTEX (sein eigener Benutzer), wie bei TCP.

### Die eigenen Logs eines Starts

`sandbox-ai logs NAME --supervisor` zeigt die neuesten Zeilen des
`supervisor.log` des Starts NAME (was sein Launcher und sein Agent gesagt
haben: das einer Sitzung, in `~/.local/state/sandbox-ai/sessions/ID/`, oder das
eines MCP-Servers), `--launcher` die des `launcher.log` dieses Rechners (jeder
Befehl von sandbox-ai schreibt es; ohne NAME) und `--mcp-calls` die
MCP-Tool-Aufrufe, einer je Zeile (Zeit, Server, Ereignis, Tool, Entscheidung,
Grund, Argumente: die eigenen eines MCP-Servers, sonst die des
Log-Verzeichnisses des Starts, das sich die Läufe seines Projekts teilen).
`--lines N` legt fest, wie viele (Standard 200; `0`: alles Gelesene),
`--errors` zeigt nur die Fehler und Warnungen von `--launcher` oder
`--supervisor`,
`--follow` (`-f`) zeigt weiter, was geschrieben wird, bis Strg+C, auch über ein
Rotieren hinweg. Ein Blick liest höchstens die letzten 8 MiB eines Logs und
sagt das; was nach einem Geheimnis aussieht, ist maskiert wie im
`launcher.log`, und jedes Steuerzeichen (auch Bidi-Steuerzeichen) wird
maskiert dargestellt. `--json` gibt einen Blick als JSON (`lines`, `size`,
`end`, `skipped_bytes`, `restarted`), und `--since BYTES` (das `end` eines
früheren Blicks) nur, was danach geschrieben wurde: so verfolgen die
Log-Ansichten der App und der Weboberfläche ein Log, auch auf einem Host über
SSH. `sandbox-ai logs NAME --list` sagt, welche seiner Logs ein Start hat, wo
und warum nicht - ein Lauf ohne gehaltenen Start schreibt in sein Terminal und
hat kein `supervisor.log`, den Verlauf der Freigaben gibt es nur, solange er
läuft (`sandbox-ai approvals history NAME`).

```bash
sandbox-ai logs brisk-otter --supervisor -f      # das supervisor.log einer Sitzung verfolgen
sandbox-ai logs --launcher -n 50                 # die neuesten 50 Zeilen des launcher.log
sandbox-ai logs --launcher --errors              # nur seine Fehler und Warnungen
sandbox-ai logs mcp-fetch --mcp-calls            # die Tool-Aufrufe eines MCP-Servers als Zeilen
sandbox-ai logs brisk-otter --list               # welche Logs er hat, und warum nicht
```

In der Desktop-App öffnet der Rechtsklick auf einen Start in *Sitzungen*
(*Einsehen > Protokolle*) und auf einen Terminal-Tab (*Protokolle*) jedes davon in
einem Protokollbetrachter: das Supervisor-Protokoll, das Launcher-Protokoll, das
Verbindungsprotokoll, die MCP-Aufrufe, blockierte Verbindungen und
Dateizugriffe (`sandbox-ai logs NAME`) und den Verlauf der Freigaben; ein Log,
das der Start nicht hat, ist ausgegraut, mit dem Grund. Der Betrachter folgt dem
Ende, solange das Log wächst (*Folgen*), sucht mit Strg+F (F3 und Umschalt+F3:
nächster und vorheriger Treffer), bricht Zeilen auf Wunsch um, kopiert,
speichert eine Kopie und öffnet das Laufverzeichnis im Dateimanager (nur auf
diesem Rechner); ein Fenster je Start und Log, nach vorn geholt, wenn es schon
offen ist. Ein Start auf einem Host wird dort über SSH gelesen (ein begrenztes
Ende; ein Host, dessen sandbox-ai diese Optionen noch nicht kennt, braucht ein
Update). Die Seite der Starts der Weboberfläche hat dieselbe Liste (*Protokolle…*),
nur zum Lesen.

Daneben öffnet *Einsehen › Im Dateimanager öffnen ▸* (ein Terminal-Tab: *Dateimanager ▸*) einen der Ordner des
Starts im Dateimanager: jeden Arbeitsordner, sein HOME, seinen Laufordner - bei einem Start auf einem Host dort
über SFTP.

## Aktivität der Agenten

`sandbox-ai activity` zeigt, was die Agenten in einer Sandbox getan haben, als
eine Zeitleiste: Ihre Eingaben, ihre Antworten, jeden Tool-Aufruf mit
Argumenten, Ergebnis und Dauer, die Shell-Befehle, Dateiänderungen, erlaubte
und abgewiesene Verbindungen, Rückfragen, MCP-Tool-Aufrufe, Start, Pause,
Fortsetzen, Anhängen und Ende der Sitzung sowie die Tokens jeder Runde.
Subagenten (Claudes Task/Agent-Tool, die Agenten, die Codex startet, die
Task-Sitzungen von OpenCode) erscheinen unter ihrem eigenen Namen.

Während eine Agenten-Sandbox mit Log-Verzeichnis läuft (`--log-dir`, oder das
Standardverzeichnis, das der Verbindungs-Proxy führt, sofern nicht
`--no-proxy`), sammelt der Starter die Zeitleiste in `activity.jsonl` in diesem
Verzeichnis. Er liest die eigenen Protokolle der Agenten im HOME der Sandbox
und die Logs von sandbox-ai:

| Quelle | Gelesen aus | Format geprüft gegen |
|---|---|---|
| Claude Code | `~/.claude/projects/*/SITZUNG.jsonl`; Subagenten in `SITZUNG/subagents/agent-*.jsonl` | 2.1.317 |
| Codex | `~/.codex/sessions/JJJJ/MM/TT/rollout-*.jsonl`, `~/.codex/archived_sessions/` (Verlauf „legacy“ und „paginated“) | rust-v0.77.0 bis rust-v0.166.0 |
| OpenCode | `~/.local/share/opencode/opencode*.db` (SQLite, ab v1.2.0); `storage/session\|message\|part/` (JSON, davor) | v1.1.48, v1.19.5 |
| sandbox-ai | `files.jsonl`, `egress-denied.jsonl`, das `connections-*.jsonl` des Laufs, die Rückfragen des Laufs | |

Die Transkripte der anderen neun Agenten werden noch nicht gelesen: ihre Zeitleiste hat, was sandbox-ai selbst
beobachtet (Dateien, Netzwerk, Rückfragen, die Sitzung).

Alles im HOME schreibt der Agent. Dateien werden geöffnet, ohne irgendwo auf
dem Weg einem symbolischen Link zu folgen, höchstens 16 MiB je Lesevorgang;
beschädigte Zeilen werden übersprungen; eine OpenCode-Datenbank wird (bis
512 MiB, nie über einen Link) in ein privates Verzeichnis kopiert und dort mit
den defensiven Einstellungen von SQLite gelesen. Eingaben, Antworten und
Befehle bleiben bis 2000 Zeichen erhalten, andere Werte bis 500;
Dateiinhalte und Ausgaben von Tools werden nicht kopiert (nur ihre Größe; ein
fehlgeschlagener Aufruf behält die ersten 300 Zeichen seines Fehlers). Tokens,
Schlüssel und Passwörter werden geschwärzt: mit den Mustern des
Verbindungs-Logs (Anmelde-Header, Token-Formate, Passwörter in URLs, Optionen
wie `--token`), Zuweisungen wie `API_KEY=…`, privaten Schlüsseln und den
Werten von `--env` und `--secret-env`; Umgebungsvariablen erscheinen nur mit
ihrem Namen. `activity.jsonl` hat den Modus `0600`; bei 256 MiB kommt sein älterer Teil nach
`activity.jsonl.ZEIT` (gc komprimiert ihn), und die Zeitleiste geht weiter.
`--since ZEIT` und ein Lauf lesen die älteren Teile mit, und kurz nach einem Rotieren (der aktuelle Teil unter
32 MiB) liest ein `--tail`, den er nicht füllt, im neuesten älteren weiter; `sandbox-ai activity` allein zeigt den aktuellen Teil und sagt, wie viele ältere es gibt.

```bash
sandbox-ai activity                        # alle Läufe des aktuellen Projekts
sandbox-ai activity claude-3f9a1c2e        # ein Lauf, laufend oder beendet
sandbox-ai activity --session dev -f       # eine Session, live
sandbox-ai activity -k command,file -v     # nur Befehle und Dateiänderungen, mit Details
sandbox-ai activity --since 2h --json      # JSON-Zeilen für Skripte
sandbox-ai activity --runs                 # die Läufe eines Log-Verzeichnisses
sandbox-ai activity --home ~/.local/state/sandbox-ai/sessions/dev/home  # ein HOME direkt lesen
```

```
2026-11-04
  10:00:00  prompt    claude          fix the tests
  10:00:00  network   sandbox         allowed: POST https://api.anthropic.com/v1/messages → 200 (claude)
  10:00:01  reply     claude          Running the tests.
  10:00:01  command   claude          pytest -q tests · exit 1 · 2.5 s
  10:00:05  file      claude          modified /work/a.py (Edit)
  10:00:05  mcp       claude          github: get_issue · denied
  10:00:05  tool      claude          subagent Explore: Find the parser
  10:00:06  tool      claude/Explore  Grep def parse in /work
  10:00:07  approval  claude          denied: mcp__github__get_issue
  10:00:09  network   sandbox         denied: 198.51.100.7:22 (SSH to a public Git host) (rule no-ssh, ssh)
  10:00:10  tokens    claude          2 model call(s) to claude-opus-5-5: input_tokens 20, …
```

Die Agenten-Spalte zeigt `sandbox` für das, was sandbox-ai selbst beobachtet
hat (Dateien, Netzwerk, Rückfragen, die Sitzung). Optionen: `LAUF`,
`-s/--session NAME`, `-p/--project PFAD`, `-l/--log-dir VERZ` oder
`--home VERZ` wählen die Zeitleiste (Standard: alle Läufe des aktuellen
Projekts); `-f/--follow` zeigt laufend neue Ereignisse; `--since ZEIT` (`10m`,
`2h`, `3d`, `14:30`, `2026-11-04`, eine ISO-Zeit), `-k/--kind ART[,ART]` und
`-g/--grep TEXT` grenzen ein; `-n/--tail N` zeigt die letzten N; `-v` die
Details; `-j/--json` die Datensätze; `--runs` listet die Läufe. Ein beendeter Lauf wird über
seinen Canary-Eintrag gefunden, wenn er außerhalb der Standardordner protokollierte. Die Desktop-App zeigt
dasselbe auf ihrer Seite „Aktivität“ (laufende Starts zuerst, dann eine Linie, dann die beendeten, mit den Läufen des Tabs Canaries).

Jede Zeile von `activity.jsonl` ist ein Datensatz:

| Feld | Bedeutung |
|---|---|
| `v` | Schema-Version (1) |
| `time` | Zeitpunkt in UTC: `2026-11-04T10:00:01.500Z` |
| `run`, `session` | der Lauf (`claude-3f9a1c2e`, `session-NAME`) und der Sitzungsname oder `null` |
| `agent` | der Agent des Laufs: `claude`, `codex`, `hermes`, ... |
| `kind` | eine der Arten unten |
| `summary` | eine Zeile |
| `details` | alles Weitere: `tool`, `arguments`, `status` (`ok`, `error`, `denied`, `running`, …), `exit_code`, `duration_ms`, `path`, `verdict`, `rule`, `process`, `usage` … |
| `source` | `claude`, `codex`, `opencode` (das Protokoll des Agenten) oder `files`, `egress`, `proxy`, `approvals`, `sandbox-ai` (von sandbox-ai beobachtet) |
| `id` | die Kennung des Ereignisses; ein späterer Datensatz mit derselben `id` und `"update": true` ersetzt ihn (ein Tool-Aufruf, der nach fünf Sekunden noch offen ist, erscheint als `running` und noch einmal, wenn er endet) |
| `conversation`, `subagent` | die eigene Sitzungskennung des Agenten und der Subagent, wenn bekannt |

| Art | Was |
|---|---|
| `prompt` | was Sie gefragt haben (bei einem Subagenten: was sein Agent fragte), vorgemerkte Eingaben, Slash-Befehle |
| `reply` | der Antworttext des Agenten |
| `tool` | andere Tool-Aufrufe: Lesen, Suchen, Web, Subagenten, Pläne |
| `command` | Shell-Befehle, die der Agent mit seinem Tool ausführte (und `!`-Befehle, die Sie eingaben), mit Exit-Code und Dauer |
| `file` | angelegte, geänderte, gelöschte oder verschobene Dateien: durch die Bearbeitungs- und Patch-Tools der Agenten, durch Befehle (Claude meldet sie) und wie inotify sie sah (`files.jsonl`, mit `--log-dir`; keine Lesezugriffe; mehr als fünf in einem Ordner auf einmal sind ein Ereignis; der eigene Zustand der Agenten wie `~/.claude` bleibt außen vor) |
| `network` | abgewiesene Namensauflösungen und Verbindungen, geprüfte und abgewiesene Pushes, die erste Anfrage an jeden Host (mit Regel und Prozess, wenn der Proxy sie nennt); Wiederholungen werden gezählt und einmal pro Minute gezeigt |
| `approval` | die Rückfragen der Sandbox mit ihren Antworten; Tool-Aufrufe, die die eigene Berechtigungsprüfung des Agenten ablehnte |
| `mcp` | MCP-Tool-Aufrufe (`mcp__server__tool`, Codex' Namensraum `mcp__server`, OpenCodes `server_tool`) |
| `session` | Start (Workspaces, Backend), Pause, Fortsetzen, Anhängen, Lösen, Stopp-Anforderung, Ende mit Exit-Status; Unterbrechungen und Modellfehler |
| `tokens` | die Modellnutzung jeder Runde (Claude: einmal je Nachricht; Codex: `token_count`; OpenCode: je Antwort, mit Kosten) |

## Telemetrie der Agenten

Die Agenten können an ihre Hersteller melden: Nutzungsstatistiken,
Fehlerberichte, Feedback und Fehlermeldungen mit Ihrem Gespräch, geteilte
Sitzungen, OpenTelemetry-Exporte, Update-Prüfungen. In sandbox-ai ist das
**immer aus, für jeden Agenten** - Claude Code, Codex, OpenCode, Hermes Agent,
Qwen Code, DeepSeek Harness, Goose, OpenCode 2, OpenHands, nanobot, Letta Code, Pi, oh-my-pi, Mistral Vibe und ZCode; Hauptagent, die Agenten `--with` und
Helfer - und nichts schaltet es ein: Es gibt kein `--telemetry on` (seit
0.1.95). Die eigenen Schalter jedes Agenten werden gesetzt (geprüft in Claude
Code 2.1.322, Codex 0.169 und OpenCode 1.19.5; Hermes, Qwen Code, DSH, Goose und die Agenten von 0.1.97
legen ihre in ihrer eigenen Konfiguration fest, siehe ihre Abschnitte):

| Agent | immer (`--telemetry off`, Standard) | `strict` zusätzlich |
|---|---|---|
| Claude Code | `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`, `DISABLE_BUG_COMMAND`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY`, `DISABLE_AUTOUPDATER`, `CLAUDE_CODE_ENABLE_TELEMETRY=0` (sein OpenTelemetry-Export), `ENABLE_BETA_TRACING_DETAILED=0` (sein Beta-Tracing, das Traces und Logs an einen `BETA_TRACING_ENDPOINT` exportiert, was auch `CLAUDE_CODE_ENABLE_TELEMETRY` sagt) - auch als `"env"` in seinen verwalteten Einstellungen (`/etc/claude-code/managed-settings.json`) | `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` (auch Plugin- und Marketplace-Downloads, Release Notes) |
| Codex | in seiner verwalteten Konfiguration (`/etc/codex/managed_config.toml`), in `~/.codex/config.toml` der Sandbox und als `-c`-Überschreibungen auf seiner Befehlszeile: `analytics.enabled = false`, `feedback.enabled = false`, `otel.metrics_exporter = "none"`, `otel.exporter = "none"`, `otel.trace_exporter = "none"`, `check_for_update_on_startup = false` | `features.plugins = false` (der Plugin-Abgleich; die Codex-Plugins der Kits sind dann aus) |
| OpenCode | `OPENCODE_DISABLE_AUTOUPDATE`; `"share": "disabled"`, `"autoupdate": false` in `OPENCODE_CONFIG_CONTENT` und seiner verwalteten `/etc/opencode/opencode.json` (mit `"experimental": {"openTelemetry": false}`) | `OPENCODE_DISABLE_MODELS_FETCH`, `OPENCODE_DISABLE_LSP_DOWNLOAD` |

OpenCode sendet selbst keine Nutzungsstatistiken; sein OpenTelemetry-Export (an
jeden `OTEL_EXPORTER_OTLP_ENDPOINT`, was auch `OTEL_SDK_DISABLED` sagt - gemessen in
1.19.5) bekommt nie einen Endpunkt (unten).

Jeder Agent bekommt außerdem OpenTelemetry abgeschaltet - `OTEL_SDK_DISABLED=true`,
`OTEL_TRACES_EXPORTER=none`, `OTEL_METRICS_EXPORTER=none`,
`OTEL_LOGS_EXPORTER=none`, auch ein eigener Endpunkt - und die Schalter von
Werkzeugen, die er starten kann:
`DO_NOT_TRACK=1`, `OPENSPEC_TELEMETRY=0`, `HF_HUB_DISABLE_TELEMETRY`,
`NEXT_TELEMETRY_DISABLED`, `DOTNET_CLI_TELEMETRY_OPTOUT`,
`GATSBY_TELEMETRY_DISABLED`, `ASTRO_TELEMETRY_DISABLED`, und für die Skills der
eingebauten Kits `HYPERFRAMES_NO_TELEMETRY` (mit `DO_NOT_TRACK`: CLI und
media-use-Skripte von hyperframes senden keine PostHog-Ereignisse, `events` und
`feedback` senden nichts), `HYPERFRAMES_NO_UPDATE_CHECK`,
`HYPERFRAMES_NO_AUTO_INSTALL`, `HYPERFRAMES_NO_OPTIONAL_INSTALL`,
`HYPERFRAMES_SKIP_SKILLS` (keine Update-Prüfung, keine Installation einer neueren
CLI, optionaler Pakete oder von Skills zur Laufzeit) und
`SUPERPOWERS_DISABLE_TELEMETRY` (der visuelle Begleiter von superpowers lädt kein
entferntes Logo); siehe [docs/skills-review.md](../../../docs/skills-review.md).

```bash
sandbox-ai claude                       # aus
sandbox-ai claude --telemetry strict    # nur noch die Aufrufe des Modells
```

- **Ihr Standard** für jeden Start: `"telemetry": "off" | "strict"` in
  `~/.config/sandbox-ai/defaults.json`; `--telemetry` auf der Befehlszeile
  gewinnt.
- **Das frühere `on` wird übergangen, nie ein Fehler:** ein altes
  `--telemetry on` (auf der Befehlszeile, in `defaults.json`, einer
  Projektdatei, einer Vorlage, einem behaltenen Start, einer Team-Datei oder den
  Optionen einer fortgesetzten Sitzung) zählt als nicht angegeben - aus, oder
  strict, wo Ihre Standards oder der Sicherheitsmodus das sagen - und der Start
  sagt einmal: `telemetry is always off since 0.1.95; 'on' is ignored`.
  `sandbox-ai defaults set telemetry on` wird abgelehnt.
- **Sicherheitsmodi:** bei `paranoid` ist `strict` das Mindeste (ein Standard
  von Ihnen darunter wird angehoben, eine Option darunter abgelehnt).
- **Eine Projektdatei** (`.sandbox-ai.json`) darf es strenger machen.
- **Nichts, was Sie übergeben, schaltet sie wieder ein:** die Abmelde-Variablen
  werden nach `--env`, `--secret-env`, `--api-key` und `--llm` gesetzt
  (`--env DISABLE_TELEMETRY` mit `0`, `DO_NOT_TRACK=0`,
  `CLAUDE_CODE_ENABLE_TELEMETRY=1`, ein `OTEL_*`-Exporter: der Wert von
  sandbox-ai gilt, und der Start nennt jede solche Variable; eine, die ein
  bewachter Befehl ablehnen würde, etwa ein `OTEL_EXPORTER_OTLP_*`-Endpunkt,
  wird gar nicht übergeben);
  `OPENCODE_CONFIG_CONTENT` trägt immer `"share": "disabled"` und
  `"autoupdate": false`; die Argumente von Codex dürfen seine
  Telemetrie-Schlüssel nicht setzen (`-c analytics.enabled=true` wird
  abgelehnt), und ein Wert, den die `~/.codex/config.toml` eines behaltenen
  HOME anders setzt, wird dort ersetzt (der Start nennt jeden solchen
  Schlüssel). Eine `config.toml`, die sich nicht sicher ändern lässt (ein
  inline `analytics = {...}`, Schlüssel einer Tabelle nur als gepunktete
  Schlüssel), bleibt wie sie ist, mit einer Warnung: die `-c`-Überschreibungen
  des Hauptagenten gewinnen trotzdem.
- **Auch nicht von innerhalb der Sandbox.** Ein Agent kann aus seiner Shell
  eine weitere Kopie von sich starten, ohne die Variablen und Optionen des
  Launchers. Darum ist in jedem Image, das sandbox-ai baut, der Befehl jedes
  Agenten bewacht (`telemetry_guard.py` von sandbox-ai, seine aktuelle Fassung
  vom Launcher schreibgeschützt eingebunden): die Einstiegsdatei von Codex,
  Qwen Code, DSH, Letta Code, Pi und oh-my-pi (ihre Bundles hinter dem `pi` und `omp` der Images)
  importiert den Wächter zuerst; `claude`, `opencode`, `goose` und `opencode2`
  (mit dem `opencode` seines Images, demselben Binary) sind ein
  Vorschaltprogramm, das prüft und dann zum Programm wird; OpenHands und nanobot
  führen ihn beim Start jedes Prozesses ihres Pythons aus (eine `.pth` in ihrem
  venv, die der Launcher auch einbindet, sodass ein älteres Image sie hat; das
  `openhands` von OpenHands ruft ihn vor dem Canvas auf). Ein
  Argument oder eine Variable, die Telemetrie einschalten würde, wird mit
  „sandbox-ai: <Agent>'s telemetry is always off in sandbox-ai and cannot be
  turned on“ abgelehnt: eine Abmelde-Variable mit einem anderen Wert, jede nach
  Telemetrie, OpenTelemetry/OTLP, Tracing oder Datadog benannte Variable mit
  eigenem Wert (`OTEL_EXPORTER_OTLP_ENDPOINT`, `BETA_TRACING_ENDPOINT`,
  `QWEN_TELEMETRY_*` ...), die, welche eine verwaltete Konfiguration wegnehmen
  (`CLAUDE_CODE_ENVIRONMENT_KIND`, das `CLAUDE_CODE_ENTRYPOINT` einer
  Desktop-App, `OPENCODE_TEST_MANAGED_CONFIG_DIR`), das ausgeschaltete
  `PI_OFFLINE` von Pi, die Variablen von Langfuse (nanobot) und Laminar
  (OpenHands) mit eigenem Wert (`LANGFUSE_*`, `LMNR_*`), `--telemetry*` von Qwen Code
  und `-c` von Codex mit einem `analytics`-, `feedback`-, `otel`- oder
  Update-Schlüssel; jede Abmelde-Variable wird wieder gesetzt (`env -u` nimmt
  keine weg), und ein `dsh` bekommt den Patch des Launchers als letzte Ebene.
  Die eigene verwaltete Konfiguration jedes Agenten - die Ebene, die über seine
  Benutzer- und Projektdateien, seine Variablen und seine Optionen gewinnt -
  legt die Schalter ebenfalls fest, wo immer der Agent in der Sandbox
  installiert ist (das Team-Image hat alle drei: Claude Code, Codex und
  OpenCode): die verwalteten Einstellungen von Claude Code tragen die
  Abmelde-Variablen als `"env"` (das `env` einer Einstellungsdatei gewinnt über
  die Variablen, mit denen Claude Code gestartet wurde, das verwaltete über
  `~/.claude/settings.json` und `--settings`), `/etc/codex/managed_config.toml`
  die Schlüssel von Codex (über `-c` und jeder `config.toml`),
  `/etc/opencode/opencode.json` die Schalter von OpenCode (nach
  `OPENCODE_CONFIG_CONTENT`). Der Launcher übergibt keine Variable, die ein
  Wächter ablehnen würde (`--env OTEL_EXPORTER_OTLP_ENDPOINT` bleibt weg, und
  der Start sagt es). Hermes hat einen eigenen Wächter (sein Abschnitt). Vor
  0.1.96 gebaute Images haben den Wächter noch nicht: `sandbox-ai build claude
  codex opencode qwen goose dsh team` (oder `build all`) erneut; vor 0.1.97
  gebaute von OpenCode 2, Pi und Letta Code: `sandbox-ai build opencode2 pi letta`; oh-my-pi, Mistral Vibe und ZCode haben den Wächter ab ihrem ersten Bau. Was bleibt,
  offen gesagt: das Programm hinter dem Wächter über seinen eigenen Pfad zu
  starten (`node .../cli.js`, das Binary in `/usr/local/lib/sandbox-ai/real/`)
  umgeht den Wächter - die verwalteten Konfigurationen und der Proxy gelten für
  Claude Code, Codex und OpenCode trotzdem, und für jeden Agenten weist der
  Proxy seine Telemetrie-Hosts ab; übrig bleibt also ein Export an eine
  Sammelstelle, die der Agent selbst in der Sandbox betreibt; ebenso ein eigener
  DSH-Patch, der eine Exporter-Zeile von Hand hinzufügt.
- **Der Proxy lehnt sie ebenfalls ab**, wo sie an einen Host geht, den der
  Agent ohnehin braucht (der Regelsatz `telemetry`): das Ereignisprotokoll,
  die Metriken, das Feedback und geteilte Transkripte von Claude Code
  (`api.anthropic.com/api/event_logging/**` und die übrigen seiner Meldungen) und die Analytics von
  Codex (`chatgpt.com/backend-api/codex/analytics-events/**`), auch wenn ein
  Agent seine Schalter missachtet; die Anfragen an das Modell gehen durch.
  Andere Telemetrie-Hosts (Datadog, Sentry, Statsig) gehören nicht zu dem, was
  eine Sandbox standardmäßig erreicht. Ein Host mit `--no-inspect` bekommt keine
  solche Regel (der Proxy sieht seine Pfade nicht). Der Probelauf (`-n`) zeigt
  unter `"telemetry"` die Stufe, woher sie kommt und jede Variable und jeden
  Schlüssel, den sie setzt.

## Datenschutzprüfung vor dem Veröffentlichen

Ein Agent, der pushen darf, kann veröffentlichen, was Ihren Rechner nie
verlassen sollte: Ihren Home-Pfad in einer Konfigurationsdatei, die Adresse
Ihres LLM-Servers im LAN, Ihren Kontonamen auf dem eigenen Git-Server, ein
Token. sandbox-ai sucht danach, **bevor** es veröffentlicht ist, an drei
Stellen:

- **Nach jedem Lauf** auf dem Host: Für jeden beschreibbaren Workspace, der
  ein Git-Repository mit öffentlichem Remote ist, zeigt es, was der nächste
  Push veröffentlichen würde und privat bleiben sollte. Ein Remote ist
  öffentlich, sofern er kein lokaler Pfad ist, nicht auf dem Loopback dieses
  Rechners oder in einem privaten Netz liegt (RFC 1918, `.lan`, `.local`, …)
  und keiner Ihrer eigenen Git-Server aus `--git-token-*` oder
  `--git-credentials` ist.
- **In der Sandbox** als Git-Hooks für den Agenten: `pre-commit` warnt vor
  gestagten Änderungen, `pre-push` zu einem öffentlichen Remote **verweigert**
  blockierende Funde und sagt dem Agenten, sie zu entfernen oder Sie zu
  fragen. Danach läuft der eigene Hook des Repositorys (`core.hooksPath` des
  Repositorys oder `.git/hooks`). Die Hooks sind ein Hinweis: Der Agent kann
  sie überspringen (`--no-verify`, ein eigenes `core.hooksPath`), und sie
  kennen die eingebauten Regeln und was der Agent ohnehin bekommt, nicht Ihre
  Home-Pfade, E-Mail oder den Rechnernamen. Der Proxy prüft jeden Push mit
  allen Regeln, mit oder ohne Hooks: Er liest das Pack, das der Push sendet,
  jedes Objekt darin, jedes gegen seine ID geprüft (der Git-Speicher des
  Arbeitsbereichs, den der Agent schreiben kann, ist keine Quelle dafür, was
  hinausgeht). Eine Binärdatei wird nach den Canary-Token des Laufs durchsucht
  (wie sie sind, hex, base64, UTF-16) und im Log als nicht ganz gelesen genannt.
- **Von Hand**: `sandbox-ai privacy-check [PFAD ...]`, auch für Repositorys,
  die Sie vom Host aus pushen.

„Was der nächste Push veröffentlichen würde“ heißt: Commits auf lokalen
Branches, die kein Remote-Tracking-Branch hat (die Zeilen, die sie
hinzufügen, Autor, Committer und Nachricht), gestagte Änderungen, im
Arbeitsbaum geänderte Dateien und nicht ignorierte, ungetrackte Dateien.
Zeilen, die vorher schon da waren, werden nicht erneut gemeldet;
`privacy-check --all` prüft jede Datei.

Die Regeln kommen aus drei Quellen:

| Quelle | Was sie findet | Schwere |
|---|---|---|
| eingebaut | private Schlüssel; Tokens von AWS, GitHub, GitLab, Anthropic, OpenAI, Slack, Google, Stripe, npm, PyPI, Hugging Face | block |
| aus diesem Lauf abgeleitet | Ihr Home-Pfad auf dem Host, private Adressen aus `--allow-tcp`, Ihre Kontonamen auf eigenen Git-Servern, die übergebenen Tokens (nie angezeigt, nur maskiert) | block |
| | Ihre Git-E-Mail-Adresse (keine noreply-Adresse), der Name Ihres Rechners, Ihr eigener Git-Server auf diesem Rechner | warn |
| eigene Dateien | `global.rules.toml` und `PROJEKT.rules.toml` (oder `.json`; `PROJEKT` ist der Verzeichnisname des Workspaces) in `--privacy-rules VERZ`, sonst Ihr Standard `privacy_rules`, sonst `~/.config/sandbox-ai/privacy` | wie angegeben |

Eigene Regeldateien haben das Format des Datenschutz-Tors `scrub_guard`:

```toml
[[pattern]]
id = "internal-codename"
regex = '(?i)\bbluefin\b'
severity = "block"            # oder "warn"
reason = "Codename eines unveröffentlichten Produkts"

[[allow]]                     # eine Zeile, auf die das passt, wird nicht gemeldet
id = "public-docs"
regex = 'bluefin-sdk'
path_glob = "docs/*"          # optional
reason = "öffentlicher Name des SDK"
```

Das Verzeichnis muss außerhalb aller Workspaces, rw-Mounts und des
`--state-dir` liegen: Es enthält genau die Zeichenketten, die es verbietet,
und gelangt deshalb nie in die Sandbox. Die Hooks des Agenten bekommen nur
die eingebauten und abgeleiteten Regeln, ohne die Tokens. Eine Regeldatei,
die nicht lesbar ist, stoppt den Start; TOML braucht Python 3.11 oder das
Paket `tomli`, JSON geht überall.

**Ihre Regeln für jeden Start.** Legen Sie den Ordner einmal als Standard fest:

```bash
sandbox-ai defaults set privacy_rules ~/not-public   # jetzt geprüft: jede Regeldatei muss lesbar sein
sandbox-ai doctor                                    # Privacy rules: der Ordner, wie viele Dateien, lesbar oder warum nicht
```

Ein Start ohne `--privacy-rules` nimmt ihn (die App: Einstellungen › Datenschutz; die Weboberfläche: Standards); ein
Ordner, den es nicht mehr gibt, oder eine unlesbare Datei stoppt den Start mit dem Grund. Die Zusammenfassung des
Starts nennt den Ordner. Ein Ordner in einem Arbeitsordner oder einem `--mount` wird mit einer Warnung genommen: Der
Agent könnte ihn lesen oder ändern. Die Presets für Programmierung und Entwicklung lassen die Prüfung an, und die
Modi `high` und `paranoid` verweigern `--privacy-check` außer `always`.

sandbox-ai liest die Dateien von `scrub_guard` unverändert: `[meta]` und `replacement` eines Musters werden
übergangen (nichts wird umgeschrieben: ein Fund wird verweigert oder erfragt), `[[exclude]]` gilt nur für den Export
von `scrub_guard`, ausgeschlossene Pfade werden also trotzdem geprüft, und eine Projektdatei, die ein Symlink auf
eine andere Regeldatei im selben Ordner ist (`NAME-public.rules.toml -> NAME.rules.toml`), wird als diese gelesen;
jeder andere Link wird verweigert. Eine Zeile mit CR am Ende (CRLF) trifft das `$` einer Regel.

`--privacy-check always` prüft nach dem Lauf jeden beschreibbaren
Git-Workspace, `off` schaltet Prüfung und Hooks ab. `privacy-check` endet mit
1 bei blockierenden Funden und mit 2, wenn es nicht prüfen kann (Regeln nicht
lesbar, kein Repository).

**Pushes in ein Repository, dem Sie trauen: Immer erlauben.** Ein Push, dessen
Commits nur Warnungen enthalten (ein `password-in-url`, `hidden-unicode`,
`host-trusted-file` ...), fragt Sie, und die Rückfrage bietet **Einmal
erlauben**, **Für diesen Lauf erlauben** und **Immer erlauben**. *Immer erlauben*
gilt nur für das *Repository*, in das gepusht wird, und für genau die *Regeln*
der Warnungen, die die Rückfrage zeigte, und zwar für jeden späteren Lauf des
Projekts: gespeichert als `push:REGEL@REPOSITORY` in
`~/.config/sandbox-ai/approved.json` („push_warnings“, ein Eintrag je Regel), zum
Beispiel `push:password-in-url@https://git.example.org/team/app`. Das Repository
ist die normalisierte URL des Pushs: Schema, Host (klein geschrieben) und Pfad,
der Port nur, wo er nicht der des Schemas ist, ohne Benutzer und Passwort, ohne
abschließenden Schrägstrich und ohne `.git` - `https://me:pw@GIT.example.org/team/app.git/`
ist also das Repository `https://git.example.org/team/app`, ein anderer Host, ein
anderer Pfad (die Schreibweise zählt), ein anderes Schema oder ein anderer Port
ist ein anderes Repository. Eine URL, die sich nicht genau benennen lässt (eine
Query, ein `..`, ein Leerzeichen, ein Host mit Nicht-ASCII-Zeichen), wird höchstens
für den Lauf erlaubt, ebenso ein Push, zu dem die Datenschutzprüfung keine Regel
nennt.

Ein späterer Push in dieses Repository, dessen Warnungen *alle* zu den gemerkten
Regeln gehören, geht ohne Rückfrage durch (das Protokoll sagt „allowed always for
this repository and these warnings“); einer mit einer neuen Art von Warnung
fragt wieder, und seine Rückfrage nennt die Warnungen, die nicht abgedeckt sind
(„new warnings, not covered by what is allowed always for this repository:
hidden-unicode“). Eine laufende Sandbox des Projekts hält Ihr *Immer erlauben*
ab dann auch für ihre eigenen späteren Pushes; eine andere laufende Sandbox des
Projekts liest es bei ihrem nächsten Start. Blockierende Funde deckt es nie ab:
sie werden wie bisher verweigert, ebenso gelten der Geheimniswächter, die
Git-Anmeldungen, die Regeln für Push-Ziele und die Pause nach wiederholten
Verweigerungen weiter; `--decide pushes=...` entscheidet weiterhin zuerst. Das
`max_approval_scope` des Administrators und die Antwortgeltung des
Sicherheitsmodus begrenzen die Antwort wie jede andere: wo *immer* nicht erlaubt
ist, ist es eine abgeschaltete Schaltfläche (der Modus `high` erlaubt höchstens
für den Lauf, `paranoid` einmal). `sandbox-ai approvals remembered` listet die
Einträge (`allow push:REGEL@REPOSITORY  push to a repository with a privacy
warning; added ...`; „Gemerkt“ in der App unter Inspektion und die Weboberfläche
sagen „Pushes nach REPOSITORY mit der Warnung REGEL“), `sandbox-ai approvals
forget PROJEKT push:REGEL@REPOSITORY` oder „Vergessen“ nimmt einen zurück; eine
laufende Sandbox behält, was sie hält, bis sie endet.

**Ein Push, den die Prüfung nicht ganz lesen kann** (mehr als 1000 neue
Commits, eine Textdatei über 32 MiB oder über die 256 MiB, die ein Push liest,
ein Pack über 2 GiB), wird ebenfalls gefragt: Die Frage sagt, was nicht gelesen
wurde; *Erlauben* sendet ihn ungeprüft, einmal oder für den Lauf, nie immer.
`--decide pushes=allow` (oder `pushes@HOST=allow`) sendet solche Pushes ohne
Frage, `deny` verweigert sie; ohne jemanden, der gefragt werden kann (`--ask
off`), werden sie verweigert. Blockierende Funde und Canary-Token daneben
verweigern den Push weiterhin.

### Was der Agent über eine API veröffentlicht

Ein Push ist nicht der einzige Weg zu veröffentlichen: `gh issue create`, ein
Kommentar, Release-Notes, eine über die Contents-API geschriebene Datei oder
das README eines Pakets gehen als Body einer API-Anfrage hinaus. Der
Verbindungs-Proxy nimmt die Texte aus jedem Schreibzugriff (`POST`, `PUT`,
`PATCH` und `DELETE` mit Body) und prüft sie mit denselben Regeln wie einen Push zu diesem Host -
eingebaut, abgeleitet und Ihre eigenen, mit Ihren `[[allow]]`-Regeln:

| Wohin es geht | Geprüft |
|---|---|
| ein Git-Push über HTTP(S) | die Push-Prüfung: Commits, Tags, Push-Optionen |
| GitHub (REST, GraphQL, auch `/api/v3` von GitHub Enterprise), GitLab (`/api/v4`, GraphQL), Gitea, Forgejo, Codeberg (`/api/v1`), Bitbucket (`/2.0`): Issues, Pull-/Merge-Requests, Kommentare, Reviews, Releases, Gists/Snippets, Wikis, Diskussionen, Commit-Status, Labels, Dateien und Commits über die API | jeder Text; ein blockierender Fund verweigert, eine Warnung wird erfragt |
| Paket-Uploads: PyPI (`/legacy/`), npm (`registry.npmjs.org`), crates.io (`/api/v1/crates/new`), die Pakete von GitLab und GitHub | die Metadaten und das README (das Archiv selbst wird nicht entpackt) |
| jeder andere Schreibzugriff auf einen öffentlichen oder eigenen Host (eine Suche, ein Formular, eine MCP- oder Tool-API) | jeder Text; ein blockierender Fund verweigert, eine Warnung wird erfragt (`--privacy-writes publish`: aufgezeichnet, nicht erfragt) |
| Loopback, Ihr privates Netz, Ihre eigenen Git-Server | nicht geprüft, wie ein Push dorthin nicht (`--privacy-check always`: geprüft) |
| der Modellanbieter des Laufs (und sein `--llm`-Server) | nie: seine Anfragen sind das Gespräch des Agenten |

JSON (`\uXXXX`-Escapes aufgelöst), GraphQL-Variablen und -Literale,
Formulare, Multipart-Teile, gzip- und deflate-Bodys, Chunked-Bodys und
base64-Dateiinhalte werden gelesen. Ein Text-Body, der sich nicht ganz lesen
lässt (über 1 MiB, 32 MiB bei einem Paket oder Release-Anhang, eine Kodierung
wie `br` oder `zstd`), wird an einem Veröffentlichungs-Endpunkt gefragt - die
Frage sagt, was nicht gelesen wurde; `--decide pushes[@HOST]` entscheidet ihn,
und ohne jemanden, der gefragt werden kann, wird er verweigert - und bei jedem
anderen Schreibzugriff aufgezeichnet. Ein Body, der sich nicht so lesen lässt,
wie der Server ihn liest (Typ oder Kodierung doppelt genannt, gzip, das sich
nicht entpacken lässt), wird mit dem Grund verweigert. Ein binärer Body (ein AppImage, ein
Disk-Image, ein Archiv, ein Bild) geht in jeder Größe durch - ein Release-Anhang
auch mit dem Formular-Typ, den `curl --data-binary` ihm gibt -, und das
Verbindungsprotokoll sagt „not text“. Auf dem Weg wird nichts
geändert: Ein Fund wird verweigert oder erfragt, nie geschwärzt. Die Kosten:
Ein kleiner Schreibzugriff (einige hundert Bytes) dauert etwa 0,5 ms länger.

Eine Verweigerung ist ein `403` mit einer JSON-`message` (und den `errors` von
GraphQL), die die Regel, ihren Grund und die Zeile im eigenen Text des Agenten
nennt - nie das Muster oder die Zeile selbst:

```text
sandbox-ai: privacy: this issue to api.github.com was not sent: it holds what must stay private:
  line 3 of body: [internal-codename] block: codename of an unreleased product
Change the text itself (not its encoding, nor sent another way: every try is logged) and send it again; sandbox-ai-privacy-check FILE checks a text first.
```

Eine Warnung hält die Anfrage bis zu Ihrer Antwort an (`sandbox-ai approvals`,
die App, die Weboberfläche); nur die Rückfrage zeigt Ihnen die Zeile:

```text
publish this issue to api.github.com despite privacy warnings (POST https://api.github.com/repos/you/tool/issues): line 2 of body [ticket] internal ticket: see TCK-1234 - allowed for the run, later texts with warnings of ticket to api.github.com pass unasked until the run ends; always: also at later starts of the project
```

Die Rückfrage bietet **Einmal erlauben** (diese Anfrage), **Für diesen Lauf
erlauben** (die Warnungen dieser Regel an diesen Host, bis die Sandbox endet)
und **Immer erlauben** (die ID dieser Regel an diesen Host, für jeden späteren
Start des Projekts - nie den ganzen Regelsatz, nie einen anderen Host;
gespeichert als `privacy:REGEL@HOST` in `~/.config/sandbox-ai/approved.json`,
gelistet von `sandbox-ai approvals remembered` und unter „Gemerkt“ in App und
Weboberfläche, zurückgenommen mit `sandbox-ai approvals forget PROJEKT
privacy:REGEL@HOST` oder „Vergessen“). Der Sicherheitsmodus high erlaubt höchstens
für den Lauf, paranoid einmal.
Um bei den Pushes und Schreibzugriffen zu einem Host gar nicht mehr gefragt zu werden - in einem Projekt -, gilt
[`--decide pushes@HOST=allow`](network.md#paketwächter) (`sandbox-ai approvals kinds LAUF pushes@github.com=allow --keep`);
blockierende Funde werden abgelehnt, was es auch sagt.

**Welche Schreibzugriffe fragen.** `--privacy-writes every` (Standard) fragt
bei einer Warnung in jedem Schreibzugriff, den die Prüfung abdeckt;
`--privacy-writes publish` nur an den Veröffentlichungs-Endpunkten oben (die
Warnungen der anderen werden aufgezeichnet, ein `DELETE` wird nicht gelesen) -
der Umfang von 0.2.21. Blockierende Funde werden in beiden Fällen verweigert.
Ihr Standard: `sandbox-ai defaults set privacy_writes publish` (Einstellungen ›
Datenschutz in der App, Vorgaben in der Weboberfläche; das Einschränken wird
vorher erfragt). `doctor` und die Zusammenfassungszeile des Starts sagen, was
gilt; die Modi high und paranoid halten `every` und verweigern `publish`.

Mit `--ask off` wird eine Warnung aufgezeichnet, wie die Warnungen eines Pushs;
`--ask allow` beantwortet sie mit „erlauben“ für den Lauf. Jeder Fund ist ein Eintrag: das
`"privacy"` des Verbindungsprotokolls (Host, Art, Regel-IDs und Schweregrade,
nie der Text), Aktivität, Schutzmaßnahmen (`privacy-publish`) und
`sandbox-ai report`. `sandbox-ai privacy-check --text DATEI|-` prüft einen
Text auf dem Host genauso (Exit 1 bei einem blockierenden Fund).

**Wiederholte Verweigerungen halten die Schreibzugriffe an.** Jede
Verweigerung nennt eine Regel: Ein Agent, der Varianten eines Textes probiert,
würde lernen, wonach Ihre Regeln suchen. Darum halten 3 wegen blockierender
Funde (beliebiger Regeln: eingebaut, abgeleitet oder Ihre eigenen - eine
Zählung) verweigerte Schreibzugriffe oder Pushes innerhalb von 5 Minuten jeden
Schreibzugriff und Push, den die Prüfung abdeckt, für 15 Minuten an: Jeder wird
ungelesen verweigert, mit einem Text, der sagt, bis wann (nichts über eine
Regel), und die Vorprüfung wird ebenfalls verweigert. Ein Push bekommt ihn als
Fehlertext von git:

```text
remote: sandbox-ai: privacy: this push to github.com was not sent and not checked: the run's writes are paused until 2026-11-27T10:15:00Z (3 writes or pushes were refused by the privacy check within 5 minutes). Do not try variants of the text; change what the refusals named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).
 ! [remote rejected] main -> main (refused by the sandbox-ai privacy check)
```

 Sie erfahren es einmal - Schutzmaßnahme `privacy-pause`
(ein Fehler: die Desktop-Benachrichtigung, die App, die Weboberfläche; sie nennt
den zuletzt verweigerten Push oder Schreibzugriff) - und die
Aktivität sagt „PAUSED by the privacy check“. `sandbox-ai net show LAUF` zeigt
die Pause; `sandbox-ai net resume-writes LAUF` („Schreiben fortsetzen…“ neben
„Untaint“ in App und Weboberfläche) hebt sie auf. Ein „Nein“ von Ihnen und eine
unbeantwortete Rückfrage zählen nicht, ebenso wenig die Funde der Vorprüfung
oder ein Push, den der Pre-Push-Hook in der Sandbox angehalten hat (der Hook
kennt die eingebauten Regeln und die abgeleiteten dessen, was der Agent
bekommt, nie Ihre).

```text
sandbox-ai: privacy: this issue to api.github.com was not sent and not checked: the run's writes are paused until 2026-11-27T10:15:00Z (3 writes or pushes were refused by the privacy check within 5 minutes). Do not try variants of the text; change what the refusals named, wait, or ask the user to lift the pause (sandbox-ai net resume-writes).
```

### Die Vorprüfung des Agenten

In der Sandbox fragt `sandbox-ai-privacy-check DATEI` (oder `-` für die
Standardeingabe) den Verbindungs-Proxy, welche Regeln ein Text trifft, bevor
der Agent ihn sendet: eine Zeile je Fund, `ZEILE: [REGEL-ID] Schwere: Grund`,
Exit 0 (sauber oder nur Warnungen), 1 (blockierend), 2 (nicht geprüft). Die
Regeln bleiben außerhalb der Sandbox. Weil es verrät, welche Regeln ein Text
trifft, ist es begrenzt: 64 KiB je Text, 256 KiB und 30 Texte pro Minute insgesamt (20 von einem Prozess), jeder Aufruf ein
Eintrag - die Aktivität zählt sie („the agent asked the privacy pre-check 211
more time(s) (212 in this run)“), die Schutzmaßnahmen (`privacy-probe`) nennen
die ersten und jede Verweigerung, und `sandbox-ai report` listet sie. Es nennt
nie ein Muster oder den gefundenen Text. Mit `--no-proxy` oder
`--privacy-check off` sagt es, dass es nicht verfügbar ist.

**Grenzen.** Die Hooks schützen vor Versehen, nicht vor einem Agenten, der
veröffentlichen will: `git push --no-verify`, `git -c core.hooksPath=…`, die
GitHub-API oder `gh` umgehen sie, und die Prüfung nach dem Lauf kommt nach einem
solchen Push; einen Git-Push über HTTP(S) hält die Push-Prüfung des
Verbindungs-Proxys trotzdem an ([Verbindungs-Proxy](network.md#verbindungs-proxy)). Muster finden, was sie beschreiben; ein Geheimnis in
unbekanntem Format, in Binärdateien oder in Dateien über 1 MiB wird nicht
gefunden. Auf dem Host führt die Prüfung nur Git-Plumbing-Befehle aus, die
kein Programm aus der Konfiguration des Repositorys starten (keine Hooks,
kein fsmonitor, keine Filter, kein textconv), und liest Dateien des
Arbeitsbaums, ohne Symlinks zu folgen.

## Berichte

`sandbox-ai report` schreibt einen Bericht über einen Lauf, über einen Start mit allen seinen Läufen und Teilen
(seinen MCP-Servern, Helfern und seinem Team), über mehrere Starts, über einen Log-Ordner oder über jeden Lauf -
laufend oder gestoppt - als Markdown, HTML oder PDF, jeweils mit Inhaltsverzeichnis und Links:

```bash
sandbox-ai report web -o web.pdf                  # ein Start (sein Name oder eine Lauf-ID) mit seinen Teilen
sandbox-ai report web api -f html -o zwei.html    # mehrere Starts in einem Bericht
sandbox-ai report --session web --since 1d        # eine Session, ab vor einem Tag
sandbox-ai report web --no-parts                  # der Start allein (Markdown auf die Standardausgabe)
sandbox-ai report --all --until 2026-11-10 -o alle.md
sandbox-ai report --project ~/src/web --json      # die gesammelten Daten, für Skripte
sandbox-ai report web --llm-traffic               # mit einem Abschnitt über die Modellanfragen (nie das Gespräch)
```

| Abschnitt | Was er enthält |
|---|---|
| Zusammenfassung | was der Bericht umfasst, wann er erstellt wurde, die sandbox-ai-Version, der Zeitraum; jeder Lauf mit Rolle, Agent, Zustand, Start, Dauer, Sicherheitsmodus, VPN oder Tor und Kill-Switch; die wichtigsten Zahlen; jeder Befund des Sicherheitsberichts, verlinkt |
| Läufe | je Lauf: ID und Name, Rolle (ein Start, ein MCP-Server, ein Helfer, ein Team-Mitglied), Agent, Backend, Start, Ende, Dauer, Exit-Status, Workspaces (und die während des Laufs hinzugefügten), Log-Ordner, Sicherheitsmodus, Preset, `--ask`, VPN/Tor, LLM-Server, MCP-Server, Kill-Switch, Taint, Telemetrie, Limits, Geräte, die Hosts und Presets, die seine Optionen erlauben, seine Startoptionen (ohne geheime Werte) |
| Statistik | Verbindungen, Anfragen und Bytes je Ziel, erlaubt, abgelehnt und fehlgeschlagen; die gestellten Fragen und wie sie beantwortet wurden; MCP-Tool-Aufrufe je Server; die von Regeln geprüften Tool-Aufrufe des Agenten; Pushes und was die Datenschutzprüfung sagte; Modellaufrufe und Tokens; die vom Agenten gesendeten Zugangsdaten (nur Namen) und die vom Proxy eingesetzten Logins; Prozesse, Dateiänderungen, Geräte, VPN-Prüfungen |
| Netzwerk | jedes versuchte Ziel: erlaubt oder abgelehnt und warum - die Freigabe (und ihr Umfang), die Regel, `--allow-host`, das Preset, die Modell-API des Agenten, `--frontier`, `--no-inspect`, was während des Laufs erlaubt wurde, oder der Grund der Ablehnung - mit den Prozessen, die es versuchten; jede abgelehnte oder weitergeleitete Namensauflösung; bei einer laufenden Sandbox, was während ihres Laufs erlaubt wurde (`sandbox-ai net show`) |
| Sicherheitsbericht | alles, was versucht oder getan wurde und nicht erlaubt war, das Schwerste zuerst: gelesene oder gesendete Köder, fehlgeschlagene VPN- und Tor-Prüfungen (ein Leck ist kritisch), fehlgeschlagene Sicherheitsprüfungen, von der Datenschutzprüfung abgelehnte Pushes, Ablehnungen durch Regeln, die Richtlinie des Administrators und den Sicherheitsmodus, mit Nein oder gar nicht beantwortete Fragen, der Taint, abgelehnte Geräte, der Kill-Switch (was er abgelehnt oder geschlossen hat, und die Kappung, die gilt), abgelehnte Verbindungen, Namensauflösungen und TLS-Handshakes. Jeder Befund: wann (zuerst und zuletzt, wie oft), der Lauf (verlinkt), durch welchen Prozess oder welches Tool, das Urteil, was zu tun ist, das Log, aus dem er stammt |
| LLM-Verkehr | nur mit `--llm-traffic`: pro Lauf mit LLM-Verkehrsprotokoll jede Modellanfrage (die neuesten 500) mit Modell, Status, Dauer, Tokens, Abschlussgrund, wie viele Nachrichten neu waren, den angeforderten Werkzeugaufrufen und was der Schleifenschutz tat, und ihre Summen; das Gespräch selbst steht nie in einem Bericht (`sandbox-ai llm traffic --markdown` schreibt es) |
| Anhang | jede gelesene Log-Datei (ihre Größe, wie viel davon gelesen wurde, wie viele ältere Zeilen ausgelassen wurden), was nicht gelesen werden konnte, und was sandbox-ai nicht aufzeichnet |

Der Bericht entsteht aus dem, was sandbox-ai aufzeichnet: der Lauf-Registry (und, bei einer laufenden Sandbox,
der Antwort ihres Supervisors auf `net show` und ihrem Kill-Switch), den Start-Verzeichnissen und ihrer
Geschichte und dem Log-Ordner jedes Laufs (`activity.jsonl`, `safeguards.jsonl`, `connections-*.jsonl`,
`egress-denied.jsonl`, `dns.jsonl`, `canaries.jsonl`, `vpn.jsonl`, `tools.jsonl`, `mcp-calls.jsonl`,
`devices.jsonl`, `workspaces.jsonl`, `files.jsonl`, `processes.jsonl`) sowie den Aufruf-Logs der MCP-Server. Hat
ein Lauf `safeguards.jsonl`, sind dessen Einträge die Befunde (mit ihrer Abhilfe); bei einem älteren Lauf werden
sie auf dieselbe Weise aus den Logs selbst gebildet. Jedes Log wird von seinem Ende her und nur so weit gelesen
(32 MiB eines Logs, 256 MiB aller): der Anhang sagt, was ausgelassen wurde. Jeder Text geht durch die Schwärzung
des Aktivitätslogs (Token-Formate, Muster von Zugangsdaten, die Köder-Tokens des Laufs): in keinem Format
erscheint ein Geheimnis. Die Datei wird mit Modus 0600 geschrieben; sie nennt Hosts, Pfade und Befehle der Läufe,
geben Sie sie also mit Bedacht weiter.

Was nicht aufgezeichnet wird, kann kein Bericht zeigen: wann der Kill-Switch gesetzt oder aufgehoben wurde (nur die
Kappung, die während eines Laufs gilt, und was sie abgelehnt oder geschlossen hat, stehen im Log); warum die
Netzwerkoptionen eine Verbindung durchließen (der Proxy protokolliert keinen Grund: der Bericht nennt die Option,
das Preset oder den Anbieter, zu dem sie passt); die Optionen eines nicht behaltenen Laufs, sobald er endete; was
während eines Laufs erlaubt wurde, sobald er endete; der Lauf eines Firewall-Drops, einer Namensauflösung, einer
Dateiänderung oder eines Prozesses (sie zählen für den Lauf, der zu der Zeit lief); Lesezugriffe auf Ihre Dateien.

## Geplante Läufe

`sandbox-ai schedule` startet einen Agenten nach Zeitplan oder auf ein Ereignis hin und hält von jedem Lauf einen
Bericht fest: ein nächtliches Review, Updates der Abhängigkeiten, die Sichtung fehlschlagender Tests. Jeder Lauf ist
ein gewöhnlicher Start unter denselben Regeln - Sicherheitsmodus, Netz, Freigaben, Grenzen, Telemetrie aus - mit dem
Einmal-Modus des Agenten und dem `--ask` des Zeitplans:

```bash
sandbox-ai schedule add nightly --at 02:30 --prompt "Prüfe die Commits von gestern" -- claude -w ~/src/app
sandbox-ai schedule add deps --cron "0 6 * * 1" --commit deps-update -- codex --offline -- exec "Aktualisiere"
sandbox-ai schedule add triage --on-push ~/src/app --ask allow --limit 30m --prompt "Sichte die Tests" -- qwen
sandbox-ai schedule add upgrades --every 1w --preset dependency-upgrade -- codex   # die Aufgabe der Vorlage
sandbox-ai schedule add board-run --every 1d --board nightly-board --prompt "Mach mit dem Plan weiter"
sandbox-ai schedule enable                  # der Timer des Benutzers: systemd --user (Linux), ein LaunchAgent (macOS)
sandbox-ai schedule list                    # wann, Agent, ask, nächster und letzter Lauf; ob der Timer läuft
sandbox-ai schedule show nightly            # seine Einstellungen, die Befehlszeile des Starts, die nächsten Zeiten
sandbox-ai schedule run-now nightly --wait  # ein Lauf jetzt, so wie der Timer ihn starten würde
sandbox-ai schedule history nightly         # seine Läufe: warum, Status, Dauer, was sich änderte, die Zusammenfassung
sandbox-ai schedule report nightly          # Zusammenfassung und Bericht des letzten Laufs (Markdown); oder ein RUN
sandbox-ai schedule pause nightly           # resume macht weiter (was inzwischen fällig war, wird nicht nachgeholt)
sandbox-ai schedule remove nightly --keep-history
sandbox-ai schedule remove nightly --stop         # ein Lauf, der gerade läuft: sein Start zuerst gestoppt (im Terminal gefragt)
sandbox-ai schedule disable                 # der Timer aus; die Zeitpläne bleiben
```

**Wann.** `--every 30m|2h|1d|1w|1h30m` zählt echte Zeit ab dem Anlegen; `--at HH:MM` (jeden Tag) oder
`--at "JJJJ-MM-TT HH:MM"` (einmal; eine vergangene Zeit wird abgelehnt) und `--cron "M H TAG MONAT WOCHENTAG"` (Listen, Bereiche, Schritte, Namen,
`@daily`, `@hourly` ...; Monatstag und Wochentag beide angegeben: einer von beiden genügt, wie bei cron) folgen der
Uhr an der Wand. In der Nacht, in der die Uhr vorspringt, läuft eine übersprungene Zeit beim Sprung; in der Nacht, in
der sie zurückspringt, läuft eine doppelt gezeigte Zeit einmal. `--on-push REPO` (mit oder ohne Zeitplan): ein Lauf,
wenn sich ein Branch oder Tag dieses lokalen Repositorys (bare oder nicht) bewegt hat. Läufe, die verpasst wurden,
weil der Rechner aus war oder schlief, laufen beim Aufwachen einmal (`--missed once`, der Standard) oder entfallen
(`--missed skip`); der Verlauf sagt es so oder so. Nie zwei Läufe eines Zeitplans zugleich: ein Lauf, der fällig
wird, während der letzte noch läuft, entfällt und wird vermerkt. `--limit DAUER` (Standard 60m): ein Lauf, der dann
noch läuft, wird beendet (`sandbox-ai stop`, dann seine Prozessgruppe).

**Was.** Nach `--` der Start so, wie `sandbox-ai AGENT` ihn nimmt: der Agent mit seinen Optionen (`--workdir
ORDNER`, standardmäßig der Ordner von `schedule add`, ist, wo er startet - sein `/work`, wenn die Optionen nichts anderes
sagen). Die Aufgabe: `--prompt TEXT` oder `--prompt-file DATEI` kommt in den Einmal-Modus des Agenten - `claude -p`,
`codex exec`, `opencode run`, `opencode2 run`, `hermes --oneshot`, `qwen --prompt`, `goose run --text`, `openhands
task`, `nanobot agent --message`, `letta -p`, `pi -p`, `dsh headless` - oder die Einmal-Form des Agenten steht nach
dem eigenen `--` des Starts; ein Agent ohne sie wird abgelehnt. `--preset NAME` (mit `--preset-value
SCHLÜSSEL=WERT`) startet mit dieser Vorlage, ihre erste Aufgabe ist die Aufgabe, wenn `--prompt` keine gibt;
`--board NAME` startet ein hier gehaltenes Board (`sandbox-ai board list`: sein Agent und seine Optionen; die
Aufgabe ersetzt seine Agent-Argumente). Was ein Zeitplan selbst setzt, wird unter den Optionen des Starts
abgelehnt: `--name` (jeder Start heißt NAME-MMTThhmmss), `--session`, `--tmux`, `--ask`, `--dry-run`, `--preset`.
Einen Zeitplan ändern: `schedule add NAME --replace ...` (sein Verlauf bleibt).

**Fragen in der Nacht.** Niemand beantwortet sie: `--ask off` (der Standard) lehnt ab, was nicht erlaubt ist, ohne zu
fragen, `--ask allow` erlaubt jede Frage sofort und hält sie fest (`sandbox-ai approvals history`), `--ask on`
lässt sie wie immer warten (`--ask-timeout`, dann scheitert der Versuch). `schedule add`, `list` und `show` sagen,
was gilt.

**Danach.** Im Verlauf des Zeitplans (`~/.local/state/sandbox-ai/schedules/NAME`, Modus 0700): jeder Lauf mit
dem Grund (fällig, verpasst, Push, jetzt), seinem Status (ok, failed, timeout, skipped, error), seiner Dauer und
einer Zusammenfassung in Markdown - der Befehl des Starts, der ask-Modus, die git-diff-Statistik dessen, was der
Agent im Arbeitsordner geändert hat (auch neue Commits; auf dem Host gelesen, ohne ein Programm, das die
Konfiguration des Repositorys nennt: keine Hooks, Filter, textconv oder fsmonitor), das Ende seiner Ausgabe
(geschwärzt) - und der eigene `sandbox-ai report` des Starts (Markdown); `schedule report NAME [RUN]` zeigt beides.
`--commit BRANCH` legt das Geänderte auf BRANCH, auf dem HEAD des Arbeitsbaums (Arbeitsordner und ausgecheckter
Branch bleiben, wie sie sind; nie der ausgecheckte Branch). `--push REMOTE` schiebt BRANCH dann dorthin - nur an die
Adresse, die der Remote beim Anlegen hatte, nachdem `sandbox-ai privacy-check` bestanden ist, und nie, wenn die
eigene `.git/config` des Arbeitsordners einen Credential-Helper, Proxy, SSH-Befehl oder eine URL-Umschreibung nennt.
Der Arbeitsordner und sein `.git` gehören dem Agenten, der Host traut beidem nicht: Er liest die Dateien des
Arbeitsbaums selbst und folgt auf dem Weg zu einer keinem Link (ein Ordner, der durch einen Link auf einen Ordner
dieses Rechners ersetzt wurde, wird nicht gelesen), er pusht aus einem eigenen Repository, das sich nur die Objekte
des Arbeitsordners leiht (es gilt Ihre Git-Konfiguration - Ihr Credential-Helper, Ihr SSH -, nie die
`.git/config` oder `config.worktree` des Arbeitsordners), und ein `.git`, das aus dem Arbeitsordner hinausführt
(ein verknüpfter Worktree, ein Submodul), bekommt weder Zusammenfassung noch Commit noch Push. `--board NAME` ist
ein auf diesem Rechner gehaltenes Board (`sandbox-ai board list`), nie eine Datei des Ordners, in dem ein Lauf
startet. `--keep-starts N` (Standard 5): die neuesten N Starts behalten ihr HOME, ältere werden gelöscht (ihre Berichte
bleiben; der Verlauf behält die letzten 200 Läufe). Eine Desktop-Benachrichtigung und die Telefonkanäle von
`sandbox-ai notify` (Ereignis `run-ended` oder `run-failed`) sagen, wie ein Lauf endete; `--no-notify` schaltet
beides ab.

**Der Timer.** `schedule enable` schreibt `~/.config/systemd/user/sandbox-ai-schedule.{service,timer}` (jede
Minute, `Persistent=true`, `KillMode=process`, damit ein Lauf den Tick überdauert) und startet ihn mit `systemctl
--user`, auf macOS `~/Library/LaunchAgents/ai.sandbox-ai.schedule.plist` (alle 60 s und beim Laden,
`AbandonProcessGroup`) mit `launchctl bootstrap`; `--dry-run` zeigt nur die Dateien. Am System ändert sich nichts:
kein root, keine crontab. Die systemd-Timer eines Benutzers laufen, solange er angemeldet ist; `loginctl
enable-linger` lässt sie ohne Anmeldung laufen (Ihre Entscheidung). Jede Minute läuft `sandbox-ai schedule tick`,
das jeden fälligen Lauf in einem eigenen Prozess startet. Ohne systemd oder launchd: `sandbox-ai schedule tick`
selbst jede Minute aufrufen.

**In der App und der Weboberfläche.** Die Seite Sitzungen hat einen Tab Zeitpläne (dieser Rechner oder ein Host):
Hinzufügen…, Bearbeiten…, Jetzt ausführen, Pausieren/Fortsetzen, Entfernen…, Verlauf… mit dem Bericht jedes Laufs,
und den Timer an oder aus - jede Schaltfläche auch im Rechtsklick-Menü der Liste; die Weboberfläche hat dasselbe auf
ihrer Seite Starts. Die Zeitpläne eines Hosts gehen über `sandbox-ai hosts run HOST schedule ...`.
