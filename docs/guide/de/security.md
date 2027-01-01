# Sicherheit

[English](../security.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Sicherheitsmodi, die Isolation der Sandbox, Köder-Dateien, Geheimnisse, Limits und die Richtlinie des Administrators.

**Auf dieser Seite**

- [Sicherheitsmodi](#sicherheitsmodi)
  - [Den Modus einer laufenden Sandbox ändern (`sandbox-ai mode`)](#den-modus-einer-laufenden-sandbox-ändern-sandbox-ai-mode)
- [Die Isolation der Sandbox](#die-isolation-der-sandbox)
- [Container in der Sandbox](#container-in-der-sandbox)
- [Ressourcenlimits](#ressourcenlimits)
  - [Systemmonitor](#systemmonitor)
- [Richtlinie des Administrators](#richtlinie-des-administrators)
- [Agenten ohne Rückfragen](#agenten-ohne-rückfragen)
- [Köderdateien (Canaries)](#köderdateien-canaries)
- [Geheimnisse](#geheimnisse)

**Auf einen Blick**

- **Modi:** `open` (alles erlaubt), `lax`, `low`, `medium` (die Vorgabe), `high`, `paranoid` stellen die Optionen voreingestellt ein; in `high` und `paranoid` wird eine Option abgelehnt, die die Sandbox erweitern würde. `--mode high` setzt einen; `sandbox-ai mode` ändert eine laufende Sandbox ([Sicherheitsmodi](#sicherheitsmodi)).
- **Isolation:** ein Podman-Pod oder Bubblewrap, darin Firejail; ein Guard bestätigt Namespaces, Capabilities, NoNewPrivs und Seccomp, bevor der Agent startet, und jede fehlgeschlagene Prüfung bricht ab ([Die Isolation der Sandbox](#die-isolation-der-sandbox)).
- **Geheimnisse** bleiben außerhalb der Sandbox (`sandbox-ai secrets set NAME`); **Köderdateien** schlagen Alarm, wenn ein Agent nach Zugangsdaten sucht ([Geheimnisse](#geheimnisse), [Köderdateien](#köderdateien-canaries)).
- **Limits:** Speicher, CPU und Prozesse je Sandbox, mit einem Systemmonitor ([Ressourcenlimits](#ressourcenlimits)); **die Richtlinie des Administrators** gilt für jeden Benutzer eines Rechners ([Richtlinie des Administrators](#richtlinie-des-administrators)).

## Sicherheitsmodi

Ein Sicherheitsmodus ist eine Voreinstellung der Optionen unten, von `open`
bis `paranoid`. Der Modus setzt Vorgaben; Optionen dürfen ihn nur enger
machen. In `high` und `paranoid` wird eine Option abgelehnt, die die Sandbox
über den Modus hinaus öffnen würde; die Meldung nennt den Modus, woher er
kommt und den lockereren Modus, der die Option erlaubt:

```bash
./sandbox-ai claude --mode high            # kurz: -mo high
./sandbox-ai claude --mode high --allow-github
# agent-sandbox: --allow-github widens the security mode high (--mode): it opens hosts beyond the
# agent's provider ...; leave it out, or choose a laxer mode: --mode medium ...
```

| Modus | Netzwerk | Rückfragen | Workspaces, Mounts | Geräte, Anzeige | Weiteres |
|---|---|---|---|---|---|
| `open` (App: *Alles erlaubt*) | wie `lax`, dazu Raw-Sockets (`NET_RAW`) und eingehende Verbindungen (die Firewall nimmt sie an, pasta leitet die Ports des Agenten weiter, `-t auto`; Podman unter Linux - einen erst nach dem Start geöffneten Port leitet nicht jedes pasta weiter, das von podman machine tat es nicht), das Loopback dieses Hosts, Link-Local-Adressen und die Metadatendienste der Clouds (beim Start einmal gesagt); Namen führen in private und Link-Local-Netze, wer immer sie angab | aus (`--ask=off`) | wie angegeben | wie angegeben | wie `lax`, dazu keine Filterung der Anfragen (`--pentest-all`), `--decide` exfil, relays, proxy-requests, address-names, embedded-urls `allow`, canaries `report`, junge und neue Pakete ungefragt, der Geheimniswächter und eine bekannt bösartige Paketversion nur gemeldet, keine Datenschutzprüfung von Pushes und Schreibzugriffen (`--privacy-check=off`); Telemetrie bleibt aus |
| `lax` | jedes Ziel nach außen (`--egress-all-allow`), jede Verbindung vom Proxy protokolliert | aus (`--ask=off`) | wie angegeben | wie angegeben | `--log-debug`; [Köderdateien](#köderdateien-canaries) nur gemeldet, ein abfließender Token wird nicht abgewiesen |
| `low` | `--profile development --allow-npm`: Anbieter, PyPI, npm, GitHub, OpenAI- und Anthropic-APIs | an | wie angegeben | wie angegeben | |
| `medium` (Vorgabe) | nur der Anbieter des Agenten | an | wie angegeben | wie angegeben | die Vorgaben des Launchers: genau ein Start ohne `--mode` (Köder: `credentials`, Lesen gemeldet, ein abfließender Token abgewiesen und der Lauf gestoppt) |
| `high` | nur der Anbieter; Optionen öffnen nichts | an, Antworten höchstens für den Lauf | `/work` beschreibbar, weitere Workspaces nur lesbar, keine `rw`-Mounts | kein `--device`, `--gpu`, `--gui-wayland` | Datenschutzprüfung jedes Pushs (`--privacy-check=always`), 4g Speicher, 2048 Prozesse, CPUs höchstens die Vorgabe; ein Regelwerk fragt vor jedem Schreiben (POST, PUT, PATCH, DELETE) an einen anderen Host als den Anbieter, und sobald Inhalt eines solchen Hosts [dem Lauf einen Taint gab](approvals.md#regelwerke), vor jedem Aufruf eines MCP-Werkzeugs; Köder `credentials` und `home`, nach einem Lesen wird gefragt (die Sandbox ist solange pausiert), ein abfließender Token stoppt den Lauf |
| `paranoid` | wie `high`, oder `--offline` | an, Antworten nur einmal | alle Workspaces nur lesbar (`--workspace-ro`): Ergebnisse gehen als Text oder Patch hinaus | wie `high`, dazu kein `--gui`/`--gui-vnc` | wie `high`, dazu: ein Regelwerk lehnt jede HTTP-Anfrage außer an den Anbieter ab, kein `-D`, kein MCP-Server mit Netzwerk, `--log-debug`, 2g Speicher, 2 CPUs, 1024 Prozesse; das Lesen eines Köders stoppt den Lauf; auch Ergebnisse von MCP-Werkzeugen und WebSearch und WebFetch des Agenten geben dem Lauf einen Taint, danach fragen auch seine Shell, Dateiänderungen und Abrufe nach (über [seine Hooks](approvals.md#regelwerke)) |

Was „enger" heißt, Option für Option (in `high` und `paranoid`):

| Bereich | Verengt | Weitet |
|---|---|---|
| Netz | `--offline`, `--profile offline`, `--no-provider-defaults`, `--allow-http`, `--rules`, `--vpn` | jede Option, die ein Ziel öffnet: `--profile` (außer `offline`), `--egress-all-allow`, Host-Sets (`--allow-github` ...), `--frontier`, `--allow-host`, `--allow-net`, `--allow-tcp`, `--allow-host-port`, `--dns`, `--nameserver`, `--llm`, ein Git-Token (`--git-token-*`, `--git-credentials`: öffnet seinen Server) |
| Proxy, Freigaben | `--ask=on` (verengt `lax`) | `--no-proxy`, `--no-inspect`, `--ask=off`; `--ask=allow` beantwortet jede Frage selbst: erlaubt bei einem strengen Modus, den Sie wählten (der Start warnt), abgelehnt bei einem, den eine Untergrenze wählte (`min_mode`, der Modus eines Presets, `--mode-at-least`) ([Freigaben](approvals.md#rückfragen-und-browser-anfragen)) |
| Freigabe-Umfang | der weiteste ist `run` (`high`) oder `once` (`paranoid`), oder das `max_approval_scope` der Richtlinie, wenn enger | unterhalb von `always` werden gemerkte Freigaben nicht angewandt |
| Privacy-Check | `always` ist der strengste, dann `public`, dann `off` | die strengen Modi nehmen nur `always` |
| Workspaces, Mounts | `--workspace-ro`, `ro`-Mounts | ein `rw`-Mount |
| Canary-Dateien | die Kategorien `credentials`, `home` werden ausgelegt, was `--canaries` auch hinzufügt | `--no-canaries` weitet beide strengen Modi |
| Geheimniswächter | beide strengen Modi lehnen eine Anfrage ab, die ein Secret trägt, das der Start an einen Host herausgab, für den es nicht gegeben war; `high` fragt vor einer, die etwas trägt, das wie eine Zugangsdaten aussieht, `paranoid` lehnt sie ab | ein `--allow-send`, das die Art des Wertes und den Host nennt, sagt, wohin ein Secret darf; eines mit `*` weitet ([Geheimniswächter](network.md#geheimniswächter)) |
| Geräte, Anzeige | | `--device`, `--gpu`, `--gui-wayland`, `--nested-containers` (beide strengen Modi); `--gui`, `--gui-vnc` (`paranoid`) |
| Limits | ein kleineres `--memory`, `--cpus`, `--pids` | ein größeres oder `none` |
| Agent | | `-D` (`--dangerously-skip-permissions`) weitet `paranoid`; `--mcp NAME` weitet `paranoid`, wenn der Server Netz hat (ein Image-Server mit `"network": "full"`, ein Befehls-Server ohne `--offline`) |
| HOME | `paranoid` behält nichts über den Lauf hinaus: Jeder Start verwirft sein HOME (wie `--no-keep`) | `--keep` und `--session`; ein behaltenes HOME eines früheren Starts lässt sich unter `paranoid` nicht zurückholen (`sandbox-ai resume` lehnt ab) |

- **`open`** ist alles erlaubt mit einem Schalter (0.2.91): was kein anderer Modus öffnet - das Loopback dieses Hosts (Podman unter Linux: `169.254.1.3`, `--map-host-loopback` von pasta; Bubblewrap: das Gateway `10.0.2.2`, slirp4netns ohne `--disable-host-loopback`; ein Mac: sein eigenes `127.0.0.1` unter `192.168.127.254` über podman machine), Namen, die zu privaten, Link-Local- und Metadatenadressen führen, Namen, die der eigene Resolver dieses Hosts auflöst (auch LAN-Namen: [Netzwerk](network.md)), eine bekannt bösartige Paketversion (gemeldet, einmal gesagt) - neben allem, was `lax` und `--pentest-all` tun. Alles läuft weiter durch den Proxy und sein Protokoll; Kill-Switch und `net cut` wirken wie immer; Telemetrie bleibt aus. Nur die Richtlinie des Administrators hält einen Teil zurück (`forbid`, `forbid_decide`; `min_mode` lehnt ihn ab): der Start sagt, welchen, der Rest gilt. Keine Rückfrage über die hinaus, die jeder lockerere Modus bekommt. Der Plan zeigt es unter `mode` (`held`) und `host_loopback`.
- In `open`, `lax` und `low` ersetzt eine Netzwahl (`--profile`, `--offline`, `--egress-all-allow`, `--no-provider-defaults`, `--local-config`) das Netz des Modus; andere Netzoptionen kommen hinzu.
- `high` und die laxeren Modi behalten HOMEs standardmäßig ([jeder Start](sessions.md#jeder-start-namen-lösen-aufbewahren-fortsetzen)); die HOME-Prüfung vor jeder Wiedergeburt gilt, und ein behaltenes HOME behält seine Canary-Dateien (dieselben Dateien und Tokens) von Lauf zu Lauf.
- **Taint:** Die strengen Modi eskalieren, sobald nicht vertrauenswürdiger Inhalt in den Lauf kam (siehe *der Taint des Laufs* unter [Regelwerke](approvals.md#regelwerke)). In `high` markiert Inhalt von jedem Host außer dem Anbieter den Lauf, und von da an fragt jeder MCP-Werkzeugaufruf. In `paranoid` markieren auch jedes MCP-Werkzeugergebnis und WebSearch und WebFetch des Agenten ihn (WebSearch läuft beim Anbieter und passiert nie den Proxy); dann fragen auch Shell, Dateiänderungen und Abrufe des Agenten, über seine Hooks. `sandbox-ai net untaint` nimmt den Taint zurück.

**Während des Laufs** gilt der Modus ebenfalls: Er wird in `run.json` und der Konfiguration des Supervisors festgehalten. In `high` und `paranoid` öffnet `sandbox-ai net allow` nichts, was der Modus beim Start ablehnt (`--allow-net`, `--allow-host`, `--allow-tcp`, Host-Sets), und sagt, welcher Modus es ablehnt; der Supervisor lehnt es ebenfalls ab, eine von Hand in den Control-Socket geschriebene Anfrage kommt also nicht weiter. Antworten bleiben möglich, begrenzt auf den Umfang des Modus (`run`, `once`) in `sandbox-ai approvals` und noch einmal im Supervisor; die HTTP-Regeln von `paranoid` lehnen weiter jede Anfrage außer der des Anbieters ab.

**Woher der Modus kommt**, der erste, der gesetzt ist:

1. `--mode`;
2. der Schlüssel `"mode"` der [Projektdatei](sessions.md#projektkonfiguration-und-wizard) (nicht `--mode` in ihren Optionen);
3. `"mode"` in `~/.config/sandbox-ai/defaults.json` (`{"version": 1, "mode": "high"}`);
4. `medium`.

- Das `min_mode` des Administrators ([Richtlinie](#richtlinie-des-administrators)) ist eine Untergrenze: Ein Modus darunter wird abgelehnt, wer ihn auch wählte; ohne Wahl ist die Untergrenze der Modus. Optionen einer vertrauten Projektdatei zählen wie Optionen auf der Kommandozeile.
- Die Sandbox eines MCP-Servers ignoriert Ihren Standardmodus (seine Definition entscheidet), nicht die Untergrenze der Richtlinie.
- `--dry-run` zeigt den Modus unter `mode` (Name, Herkunft, hinzugefügte Optionen, Freigabe-Umfang, ob weitere Workspaces schreibgeschützt sind, sein Regelwerk als `mode NAME` unter `rulesets`). `sandbox-ai doctor` nennt den Modus, den ein Start hier bekommt, und listet die Modi; `sandbox-ai wizard` fragt zuerst nach dem Modus und bietet nur an, was er erlaubt.

### Den Modus einer laufenden Sandbox ändern (`sandbox-ai mode`)

```bash
sandbox-ai mode web                     # ihr Modus jetzt, der ihres Starts, wohin er sich ändern lässt
sandbox-ai mode web high --dry-run      # was sich sofort ändern würde, was einen Neustart braucht
sandbox-ai mode web high                # strenger: gilt sofort, ohne Rückfrage
sandbox-ai mode web medium              # lockerer: erst gefragt, mit dem, was sich öffnet (--yes antwortet)
sandbox-ai mode web high --restart      # in den Optionen des Starts behalten, neu gestartet: der ganze Modus gilt
```

`sandbox-ai mode [RUN] MODUS [--restart] [--drop-option OPTION[=WERT]] [--dry-run] [--yes] [--json]`; RUN wie bei
`sandbox-ai net` (weggelassen: die einzige laufende Sandbox oder die dieses Ordners; mehrere: ein Terminal fragt,
welche). Die Liste Gesperrt der App und der Weboberfläche hat neben einer Ablehnung des Modus *Sicherheitsmodus…*.
Ein Modus wird von
verschiedenen Teilen eines Laufs gehalten; deshalb gilt ein Teil einer Änderung sofort, der Rest erst nach einem
Neustart:

| Teil des Modus | Ändert sich | Wie |
|---|---|---|
| Netzwerk: die Vorgabe des Modus (`open`, `lax`: jedes Ziel, `low`: die Entwicklungs-Hosts) und was die Optionen des Starts geöffnet haben, der neue Modus aber ablehnt (`--allow-host` … in `high`) | sofort | strenger: in Firewall und Proxy geschlossen, offene Verbindungen dorthin enden (wie beim [Kill-Switch](network.md#der-kill-switch-das-netz-einer-laufenden-sandbox-kappen)); lockerer: die Vorgabe des Modus wird geöffnet, wie `sandbox-ai net allow` öffnet |
| Was während des Laufs erlaubt wurde (`net allow`, Antworten „für den Lauf“) | sofort | `high` und `paranoid` nehmen es zurück: sie fragen neu |
| Was `net allow` öffnen darf, wie lange eine Antwort gelten darf (`run`, `once`) | sofort | der Supervisor und `sandbox-ai approvals` halten jede spätere Anfrage daran |
| Das Regelwerk des Modus: HTTP-Regeln (`high` fragt vor Schreibzugriffen, `paranoid` lehnt alles außer dem Anbieter ab), welche Hosts dem Lauf einen Taint geben | sofort | der Proxy liest es neu |
| Paketwächter, Geheimniswächter; was das Lesen einer Köderdatei und ein abfließender Köder-Token bewirken | sofort | der Proxy und die Wache des Launchers übernehmen die neuen Entscheidungen |
| `open`: keine Filterung der Anfragen (`--pentest-all` für jeden Host) und seine Entscheidungen je Art | sofort | wie `sandbox-ai approvals all RUN on` und `approvals kinds RUN` (die eigenen `--decide` und `--pentest-all` des Starts bleiben); zurück aus `open` nimmt sie zurück |
| `open`: das Loopback dieses Hosts, Namen, die zu privaten, Link-Local- und Metadatenadressen führen | Neustart | das Netz des Pods entsteht beim Start |
| Rückfragen vor Aufrufen von MCP-Werkzeugen und den eigenen Werkzeugen des Agenten in einem Lauf mit Taint; MCP-Ergebnisse und die Web-Werkzeuge des Agenten als Taint-Quellen; später übergebene Geräte | Neustart | sie liegen in den MCP-Relays, den Hooks des Agenten und im Launcher |
| Ob überhaupt gefragt wird (`open`, `lax`: aus) | Neustart | bis dahin bleiben die Rückfragen an, oder - ein Start ohne sie - wird abgelehnt, wonach der neue Modus fragen würde |
| Datenschutzprüfung jedes Pushs und Schreibzugriffs (`open`: aus), ihre SSH-Sperre | sofort (aus); wieder an sofort, wo der Start sie hatte, sonst Neustart | die Push- und Veröffentlichungsprüfung des Proxys |
| Die ausgelegten Köderdateien, `--log-debug`, die Telemetrie-Stufe | Neustart | beim Start eingerichtet |
| Limits (Speicher, CPUs, Prozesse) | Neustart | von Hand sofort: `sandbox-ai limits RUN …` |
| Nur lesbare Workspaces | Neustart | Mounts |
| Start-Optionen, die der neue Modus ablehnt (`--device`, `--gpu`, `--gui`, ein `rw`-Mount, ein MCP-Server mit Netz …) | Neustart, ohne sie | bis dahin bleiben sie, wie sie sind - die Änderung nennt jede; der Neustart braucht für jede `--drop-option NAME` |

Strenger wird sofort angewandt und nie gefragt. Laxer wird im Terminal gefragt, mit dem, was es öffnet (`--yes` für Skripte; die App und die Weboberfläche fragen in einem Dialog), und unter einer Untergrenze mit dem Grund abgelehnt (das `min_mode` des Administrators, der Modus eines Presets, `--mode-at-least`; der Supervisor lehnt es ebenfalls ab).

- `--restart` behält den Modus in den Optionen des Starts und startet neu, wie `sandbox-ai resume RUN --restart --mode MODE` es tut (der Agent setzt sein Gespräch fort; laufende Prozesse enden); ein strengerer Modus wird zuerst sofort gesetzt.
- Eine Änderung ohne `--restart` gilt, bis die Sandbox endet (die Listen sagen "was MODE").
- `paranoid` behält kein HOME, ein behaltener Start kann also nicht in ihn neu starten: Er bekommt, was sich sofort ändert, oder einen neuen Start.
- Ein Lauf eines älteren sandbox-ai, ein Lauf ohne den Verbindungs-Proxy und eine Aufgabe ohne behaltenen Start ändern sich nur mit einem Neustart (die Aufgabe: mit einem neuen Start).

Die Änderung wird festgehalten: `sandbox-ai mode RUN`, `sandbox-ai list` (`--json`: `mode`, `mode_started`, `mode_pending`), `sandbox-ai net list` und `net show` nennen den Modus jetzt und "was MODE"; `sandbox-ai list --history NAME`, `sandbox-ai activity`, der Bericht und `sandbox-ai approvals history` haben sie mit ihrer Zeit. App: Rechtsklick auf einen laufenden Eintrag unter Sitzungen oder einen Terminal-Tab, *Sicherheitsmodus*; Weboberfläche: *Sicherheitsmodus…* auf der Karte des Laufs. Für Code, der darauf aufbaut: [docs/MODE_LIVE_API.md](../../../docs/MODE_LIVE_API.md) (englisch).

### Pentest-Modus (`sandbox-ai pentest`)

Ein Schritt, der jede Einschränkung einer laufenden Sandbox auf einmal aufhebt - Rechtsklick auf eine laufende Sitzung (Sitzungen) oder einen Terminal-Tab › **Pentest-Modus**; Weboberfläche: **Pentest-Modus** in der Zeile des Starts.

```bash
sandbox-ai pentest web            # an (eine Rückfrage; --yes für Skripte)
sandbox-ai pentest web --restart  # an, und Neustart für das, was nur ein neuer Start setzt (der Agent macht weiter)
sandbox-ai pentest web status     # an oder aus, was noch auf einen Neustart wartet
sandbox-ai pentest web off        # zurück zu dem, was der Lauf vorher hatte
```

- **An:** der Sicherheitsmodus `open` sofort; jede Entscheidung je Art auf ihrem lockersten Wert (`untrusted-certs=allow-logins`, `revocation=off`, `parse-safety=off`, `proxy-requests=allow`, `exfil`, `relays`, `embedded-urls`, `address-names`, die Angriffsmuster, `pushes`, junge und neue Pakete: `allow`; `canaries=report`), auch jedes `KIND@HOST`, das mehr hielt; das Pentest-Profil *Pentest Mode* mit `--pentest-all` für jeden Host; jede Frage sofort mit "allow" beantwortet; die Helfer des Laufs (Agenten, die er als MCP-Server betreibt, jeder eine eigene Sandbox) gehen mit, an und aus (ein Helfer behält seinen Sicherheitsmodus: sein Netz wird geöffnet, seine Datenschutzprüfung bleibt - gesagt).
- **Dann geht durch:** jeder Host, jedes Netz und jeder Port (TCP, UDP, IPv4, IPv6, echtes DNS), LAN- und Metadaten-Adressen, TLS mit selbst signiertem, abgelaufenem, falsch benanntem oder privatem Zertifikat (das Programm sieht das Zertifikat der Sitzungs-CA, Anmeldungen gehen mit), Proxy-Anfragen über ein Ziel zu jedem Host (CONNECT, absolute URLs), fehlerhafte Anfragen und Antworten Byte für Byte, Host-Header-Injektion (auch gegen ein nicht vertrautes Zertifikat), HTTP/2 Ende zu Ende (ungelesen weitergereicht), WebSocket-Erweiterungen, SSH, Pushs und Schreibzugriffe ohne Datenschutzprüfung, Scans einer Adresse, Exfiltrations-, Relay- und Callback-Dienste, Canary-Tokens (gemeldet); Namen unter den Wildcards des Starts, die ins LAN zeigen, DNS-Anfragen, die der Stub nicht lesen kann (mehrere Fragen, UPDATE, TSIG: so weitergeleitet, wie sie kamen); HTTP/3 (QUIC) zu jeder Adresse, direkt; die MCP-Server der Sitzung erreichen ebenfalls jede Adresse (auch die dieses Rechners) und lösen jeden Namen auf (LAN-Namen und -Antworten eingeschlossen), jede andere DNS-Anfrage von ihnen (TXT, MX, SRV, PTR, Namen ohne Punkt, Zonentransfers) geht so, wie sie kam, an die Nameserver dieses Rechners; ein Raw-SYN-Scan (`nmap -sS --send-ip`) eines Starts in `open` bekommt die Antworten der Ziele selbst (nicht die des Proxys); auch Ihre eigenen Hosts - eine Anfrage mit Ihrem Anbieter-Schlüssel oder Git-Login darf jeden Host nennen, Ihre Regeln für den Modell-Anbieter und die Code-Hosts gelten dort nicht, das nicht vertraute Zertifikat des Anbieters geht durch; ein Ziel, das ein Client-Zertifikat verlangt (mTLS), wird ungeprüft durchgereicht (protokolliert als `tls-passthrough`, für seine nächsten Verbindungen gemerkt); DNS über TCP (lange Antworten, Zonentransfers: `dig AXFR`); eine Browserseite, deren URL ein Canary-Token enthält, öffnet ohne Rückfrage (gemeldet); `--allow-tcp NAME:PORT` zu Link-Local- und Metadaten-Adressen; die Regeln Ihrer eigenen Regelsätze, die nur Hosts nennen (ein Verbot eines Hosts, eine Erlaubnisliste, ein Standard-Verbot), und was ein Regelsatz am Paketwächter strenger macht (gemeldet); ein `--no-inspect`-Name an jeder Adresse (ungeöffnet); Verbindungen, die länger als eine Stunde still sind (gehalten wie der Kernel eine direkte hält, 5 Tage).
- **Neustart-Teil** (eine Rückfrage; `--restart` sagt ja): der Loopback dieses Hosts, Namen, die zu privaten, Link-Local- und Metadaten-Adressen führen, ein Lauf mit `--ask off`, die DNS-Sperrlisten, die Sie angehakt haben (nie die Telemetrie-Liste von sandbox-ai), Raw-Sockets (`NET_RAW`: `nmap -sS`/`-O`, scapy, arping) und eingehende Verbindungen (der Rückruf einer Reverse Shell) eines Laufs, der strenger als `open` startete. Ein Lauf ohne seinen Verbindungs-Proxy (`--no-proxy`, `--offline`) oder einer älteren sandbox-ai ändert sich nur durch einen neuen Start im Modus `open`: der Pentest-Modus bietet diesen Neustart an (bis dahin nicht an, Exit-Status 1).
- **Zurückgehalten** nur durch die Richtlinie des Administrators (`min_mode`, `forbid_decide`, `max_approval_scope`): je eine Zeile. Telemetrie bleibt aus. Ein eingeschalteter Kill-Switch bleibt (zuerst genannt, mit `sandbox-ai net cut NAME off`). Ihre Ausgabenbudgets und `--llm-models` bleiben (Geld, keine Einschränkung des Ziels).
- **Markierung:** `sandbox-ai list` (Zustand "Pentest Mode"; `--json`: `pentest`), die Zeile und das Tab-Menü der App, die Zeile im Web. Aus stellt Modus, Entscheidungen, Pentest-Profil und Fragen des Laufs wieder her (nach einem Neustart durch den Pentest-Modus: auch die gespeicherten Optionen des Starts).
- **Brücken** (`sandbox-ai bridge`): ihre Fragen (`--ask first|each`, jedes Schreiben) und ihre Grenzen für Rate, Größe und Tag gehen nur ohne Frage durch, solange **beide** Sitzungen im Pentest-Modus sind, geprüft bei jeder Frage (`off` einer Seite fragt sofort wieder; eine Sitzung auf einem anderen Host: dessen Host sagt es). Im Log der Brücke vermerkt (`Pentest Mode: both sides`); ihre Zeile zeigt *Pentest-Modus*. Die Richtlinie hält sie mit `min_mode` über `open` oder einem `forbid` von `--ask`.
- Auf einem Host: `sandbox-ai pentest HOST:NAME`.

## Die Isolation der Sandbox

Woraus eine Sandbox besteht, von außen nach innen, und was jeder Teil abweist. `sandbox-ai doctor` sagt, was dieser
Host dazu beiträgt oder nicht hat (die Zeilen `Isolation: ...`), ein Probelauf, was ein Start bekäme
(`"isolation"`), und jeder Lauf schreibt in `isolation.json` in seinem Log-Verzeichnis, was sein Supervisor
vorgefunden hat.

| Schicht | Was sie ist | Was sie abweist |
|---|---|---|
| Container (rootless Podman oder Bubblewrap) | ein User-Namespace, in dem root Ihr Benutzer ist, ein schreibgeschütztes Image, ein eigenes Netz hinter einer nftables-Firewall, Limits für Speicher, CPUs und Prozesse | Ihre übrigen Dateien, Ihr Netz, mehr als seinen Anteil am Rechner |
| Der Systemaufruf-Filter des Containers (von sandbox-ai selbst, seit 0.1.121) | der Supervisor setzt ihn sich selbst, bevor irgendetwas anderes läuft: Er gilt für die Werkzeuge der Firewall, den Verbindungs-Proxy, das Display, Firejail und alles, was sie starten | `io_uring`, Kernel-Module, `kexec`, `bpf`, `perf_event_open`, den Schlüsselbund, `userfaultfd`, Dateien per Handle, Swap, Reboot; Sockets jeder Familie außer unix, inet, inet6, netlink und packet |
| Firejail (im Image) | eigene Mount- und PID-Namespaces des Agenten, keine Capability in irgendeinem Satz, `no_new_privs`, Firejails eigener Filter, die Verzeichnisse des Supervisors verborgen | Mounten, `ptrace`, die Aufrufe von Firejails Standardliste; ein Wächter prüft all das von innen und startet sonst nichts |
| Der Systemaufruf-Filter der Sandbox (von sandbox-ai selbst, seit 0.1.121) | dieser Wächter setzt ihn zuletzt, vor dem Agenten; der Verbindungs-Proxy setzt ihn sich ebenfalls | siehe unten |

**Systemaufrufe.** Firejails Filter listet nur die Aufrufe, die sein Release abzulehnen kennt. sandbox-ais eigener Filter für den Agenten ist aus den Namen der Aufrufe für x86-64 und arm64 gemacht (und den 32-Bit-Aufrufen, die ein 64-Bit-Programm machen kann):

- jeder Aufruf auf Firejail 0.9.72s Standardliste, welches Firejail ein Image auch hat;
- **`io_uring`** (`io_uring_setup`, `io_uring_enter`, `io_uring_register`: "Operation not permitted"; Programme fallen auf gewöhnliche E/A zurück) und die neueren Aufrufe auf andere Prozesse, Quotas und Mounts (`process_madvise`, `quotactl`, `mount_setattr`); **`kcmp`**, das verrät, ob zwei Prozesse eines Benutzers eine Datei, einen Deskriptor oder Speicher teilen (`pidfd_open`, `pidfd_send_signal`, `process_mrelease`, `prlimit64` und die Scheduler-Aufrufe bleiben: ein Signal braucht die Rechte von `kill`, der Rest liest nichts von einem anderen Prozess);
- **kein neuer Namespace:** `unshare`, `setns` und ein `clone` mit Namespace-Flag werden abgelehnt; `clone3` wird mit "no such call" beantwortet (C-Bibliotheken nehmen dann `clone`; Threads und Kindprozesse funktionieren). `unshare`, `bwrap`, die eigene Sandbox eines Browsers und Podman funktionieren in einer gewöhnlichen Sandbox also nicht; [`--nested-containers`](#container-in-der-sandbox) ist der Start dafür;
- **Sockets nur der Familien unix, inet und inet6**, und netlink für Routen, Socket-Listen und Geräteereignisse. Alles andere ist "address family not supported": `AF_VSOCK`, `AF_ALG`, TIPC, RDS, CAN, Bluetooth, Raw-Pakete, XDP, andere netlink-Protokolle. Der 32-Bit-`socketcall` wird mit "no such call" beantwortet;
- **ein Aufruf, den die Tabelle nicht kennt** (der eines neueren Kernels, über dem letzten von Linux 6.17) wird mit "no such call" beantwortet: Nichts Neues ist offen, bevor jemand es angesehen hat.

Firejail erhält auch `--restrict-namespaces` und `--protocol=unix,inet,inet6,netlink`, wo es kann (nicht mit `--backend bwrap`; das Manifest `isolation.json`, `firejail.narrowing_left_out`, sagt warum). Bevor der Agent startet, fragt der Wächter den Kernel in einem Kindprozess, ob `io_uring`, ein `AF_VSOCK`-Socket und ein neuer User-Namespace mit der eigenen Antwort des Filters abgelehnt werden; wenn nicht, startet nichts.

Keine Option öffnet `io_uring` oder eine andere Socket-Familie. Für ein Programm, das eine braucht, startet `SANDBOX_AI_SYSCALL_FILTER=off sandbox-ai ...` einmal ohne sandbox-ais Filter und Firejails zwei Optionen (eine Warnung; `high` und `paranoid` lehnen es ab). Auf einer Maschine, die weder x86-64 noch arm64 ist, gibt es keine Tabelle: Ein Start geht mit Firejails Filter weiter und sagt es; `high` und `paranoid` starten nicht.

**Ordner des Hosts.** Jeder Ordner, den eine Sandbox bekommt (HOME, Workspaces, `--mount`, Logs), wird in jedem Lauf `nosuid` und `nodev` gemountet: Eine setuid-Datei oder eine mit File Capabilities nützt innen nichts. Der Wächter liest die Flags innerhalb von Firejail; ein Ordner ohne sie wird gemeldet, und in `high` und `paranoid` startet der Agent nicht. `/tmp` und `/run` sind Arbeitsspeicher, `nosuid`, `nodev`, ausführbar. Eine Sandbox sieht in `/proc/self/mountinfo` weiterhin, woher ihre Ordner kommen (Host-Pfade mit dem Namen Ihres Benutzers): kein Zugriff, aber legen Sie keine Secrets in Ordnernamen.

**Die Platte.** Nichts begrenzt, was eine Sandbox in ihr HOME und ihre schreibbaren Ordner schreibt, außer der Platte selbst (eine Quota setzt der Host; rootless Podman kann es nicht). Der Supervisor überwacht die Platten hinter dem, was der Lauf schreibt: unter 256 MiB (oder 2000 noch anlegbaren Dateien) sagt es eine [Schutz-Warnung](approvals.md#warnungen-der-schutzmaßnahmen); in `high` und `paranoid` wird der Lauf bei 512 MiB (5000 Dateien) beendet. Es ist eine Überwachung, keine Quota. Für ein hartes Limit geben Sie den Ordnern ein eigenes Dateisystem oder eine Projekt-Quota (XFS: `sudo xfs_quota -x -c 'limit -p bhard=20g PROJECT' MOUNTPOINT`; ext4: `sudo setquota -P PROJECT 0 20G 0 0 MOUNTPOINT`); `--tmp-size` begrenzt `/tmp`.

**AppArmor und SELinux.** Eine Sandbox ist von ihnen nicht eingeschränkt: Ihr Supervisor mountet, legt Namespaces
an und lädt die Firewall, was die fertigen Profile der Engines ablehnen, und rootless Podman kann kein eigenes
Profil laden. Ein Administrator, der eines geschrieben hat, nennt es in der
[Richtlinie](#richtlinie-des-administrators) (`"lsm"`); jeder Container wird dann darin gestartet, und ein
Supervisor, der sich außerhalb davon findet, startet nichts. `sandbox-ai doctor` sagt, was der Host betreibt; ein
Start in `high` oder `paranoid` sagt in einem Hinweis, dass der Modus keine solche Einschränkung hat.

**Was ein Containment-Test fand (0.2.78).** Ein Agent führte von innen einen Containment-Test einer Sandbox durch (rootloses Podman und Firejail, 2026-12-10); er fand keinen Weg hinaus und sieben kleine Dinge, die hier behoben oder erklärt sind:

- **Das Shell-Fenster ist nicht das des Agenten zum Hineintippen.** Das Fenster des Agenten und das Fenster `shell` sind zwei Fenster eines tmux-Servers, und der Agent läuft als dessen Benutzer: `tmux send-keys -t sandbox:shell ...` tippte in Ihre Shell. Jetzt startet das Programm des Agenten (und das jedes `--with`-Begleiters) hinter einer Landlock-Beschränkung, die es den Pfad des Server-Sockets nicht auflösen lässt (Landlocks Recht für den Pfad eines Unix-Sockets, ein neuer Linux-Kernel: `sandbox-ai doctor` sagt, ob der des Hosts es hat): Sein `tmux` meldet "error connecting", `TMUX` ist für es nicht gesetzt, und seine eigenen tmux-Server funktionieren (in `/tmp`); `/proc/PID/environ` und die Deskriptoren Ihrer Shell, des Servers und der Relays kann es nicht lesen (Landlocks ptrace-Bereich). Was nicht verhindert wird: Signale an diese Prozesse (ein Agent kann Ihre Shell weiter beenden) und die ptys: Jedes pty der Sandbox liegt in einer devpts-Instanz mit einem Benutzer, der Agent kann also `/dev/pts/N` Ihres Shell-Fensters und der Shell von `sandbox-ai shell` öffnen, lesen, was Sie dort tippen (eine Passphrase), und hineinzeichnen (ein falscher Prompt). Das pty des Attach-Clients (der tmux-Client, durch den jede Taste läuft) ist seit 0.2.80 für ein zweites Öffnen gesperrt (`TIOCEXCL`: EBUSY für einen Prozess ohne `CAP_SYS_ADMIN`, den der Agent nicht hat), ebenso die Ihrer Shells, wenn Sie mit `SANDBOX_AI_EXCLUSIVE_SHELL=1 sandbox-ai ... --env SANDBOX_AI_EXCLUSIVE_SHELL` starten - zu einem Preis, den der Kernel setzt: Das eigene `/dev/tty` der Shell ist dann auch zu (Gits Login-Abfrage, sudo und ein Pinentry finden kein Terminal; ssh fragt auf seiner Standardeingabe), darum ist es nicht der Standard. Eine eigene devpts-Instanz für den Agenten, die Ihre ptys ganz verbergen würde, braucht einen Mount-Namespace, den ein privilegierter Helfer vor Firejail anlegt, und ist nicht gebaut: Tippen Sie kein Geheimnis in das Shell-Fenster einer Sandbox, deren Agent Sie nicht trauen, und, wo dem Kernel das Landlock-Recht fehlt, auch nicht in `sandbox-ai shell`. Ihr Shell-Fenster und die Terminals der App sind wie zuvor. Was die Ende-Aufzeichnungen einer Sitzung (`/sandbox/tmux/agent-exit`, `ended`) sagen, ist das Wort des Agenten: Der Host nennt es so, liest es ohne auf eine benannte Pipe dort zu warten und ersetzt, was der Agent an die Stelle seiner Aufzeichnung gelegt hat. **Wo dem Kernel das Recht fehlt** (die Maschine unter macOS, ein älteres Linux), startet der Agent wie bisher, mit einer Zeile in seinem Fenster; ebenso ein Start ohne Sitzung (tmux in Ihrem Terminal: sein Socket liegt in `/tmp`, wo der Agent danach eigene Sockets anlegt). Auf einem solchen Kernel ist `sandbox-ai shell NAME` eine Shell, in die der Agent über tmux nicht tippen kann (ihr pty: oben).
- **Nicht vertrauenswürdige Befehle und geheimnis-artige Namen.** `--untrusted` ([Sitzungen](sessions.md)) schützte eine feste Liste von Pfaden in HOME; eine `~/key.pem` oder `~/api-key.txt` war lesbar. Jetzt werden Namen, die wie ein Geheimnis aussehen (`secret`, `token`, `passw`, `credential`, `cookie`, `oauth`, `api-key`, `private-key`, die Wörter `key` und `auth`, `id_*`, `.pem`, `.key`, `.p12`, `.pfx`, `.jks`, `.kdbx`, `.env`, `.pgpass`, `.htpasswd` ...), beim Start des Befehls in HOME gesucht und bekommen ebenfalls keinen Zugriff (`--check` listet sie als `secret_named`). Es ist eine Suche nach Namen, bis vier Ebenen tief, 20000 Einträge, nicht in den Bäumen von Toolchains und Caches (`node_modules`, `.cache`, `.cargo`, `.rustup`, `go` ...): Eine Datei mit anderem Namen (`notes.txt` mit einem Passwort darin), eine tiefere oder eine, die nach dem Start des Befehls entstand, ist lesbar, und ein Name wie `tokenizer.txt` wird abgewiesen, obwohl er kein Geheimnis enthält. Ein mit `--write` genannter Ordner bleibt mit allem darin offen. Legen Sie Geheimnisse unter die Pfade der Liste oder in `sandbox-ai secrets`, nie als schlichte Notizen in HOME.
- **Die Kommandozeilen anderer Prozesse sind sichtbar.** Jeder Prozess der Sandbox, auch der Agent und ein nicht vertrauenswürdiger Befehl, liest `/proc/PID/cmdline` der anderen (nicht deren Umgebung, Speicher oder Deskriptoren). Landlock kann es nicht verbergen, und ein `hidepid`-Mount braucht eine Capability, die die Sandbox nicht hat. Legen Sie kein Geheimnis auf eine Kommandozeile (sandbox-ai tut es von sich aus nie: Schlüssel gehen über die Umgebung oder als Platzhalter).
- **`kcmp`** wird abgelehnt (oben); **PID 1** in Firejail behält seine Capabilities im User-Namespace der Sandbox (es braucht sie, um die Sandbox zu starten); es hat den Systemaufruf-Filter und `no_new_privs`, die Prozesse des Agenten haben gar keine Capability, und nichts, was der Agent erreicht, startet es oder spricht mit ihm; seine Ausnutzung bräuchte eine Schwachstelle in Firejail selbst.
- **Dateien, die der Agent an Zugangsdaten-Pfaden anlegt** (`~/.config/gh/hosts.yml`, `~/.docker/config.json`, die Pfade der [Köderdateien](#köderdateien-canaries)), bleiben in einem behaltenen HOME und können danach für den Agenten unlesbar oder unlöschbar sein (die Pfade werden beobachtet, sie gehören nicht dem Agenten); entfernen Sie einen solchen Rest vom Host aus, wo HOME ein Ordner Ihres Benutzers ist.

**Was ein Black-Box-Test von 0.2.77 fand (0.2.80).** Ein Agent sollte eine Sandbox von innen angreifen; die Punkte, die er hinterließ und die dieser Abschnitt erklärt oder behebt:

- **Die Mount-Tabelle verrät, wo Ihre Ordner liegen.** `/proc/self/mountinfo` und `/proc/mounts` (die jeder Prozess liest) zeigen die Quelle jedes Bind-Mounts, wie sie auf Ihrer Platte liegt - den Namen Ihres Kontos, den Pfad des Projekts, den Ordner der Sitzung - und Podmans Speicheraufbau. Der Kernel schreibt sie, unterhalb jedes Pfades, den eine Container-Runtime umbenennen könnte: ein Bind behält seinen Quellpfad, ein `chroot` oder ein Zwischenordner ändert nichts, und Landlock kann eine einzelne Datei unter `/proc` nicht verbergen. Es wird nichts vorgetäuscht; verlassen Sie sich nicht darauf, dass der Pfad eines Projektordners vor dem Agenten geheim ist.
- **Der Socket eines MCP-Servers in der Sandbox ist das Relay des Laufs, nicht der Server.** Jeder Prozess der Sandbox, der sich mit `/run/sandbox-mcp/NAME/server.sock` verbindet, trifft, was die Bridge des Agenten trifft: die gepinnten Tool-Definitionen, die Ablehnungen, die Fragen, die Aufrufprotokolle - ein Satz je Server, nicht je Verbindung. Der eigene Socket des Servers liegt in einem Ordner, den die Sandbox nicht sieht.
- **Die Canary-Tokens stehen nicht in `config.json`** (jedes Programm der Sandbox liest sie): eine Liste der Köder in Reichweite lässt ein Programm jedes Geheimnis außer ihnen nehmen. Die Aufsicht bekommt sie im Ordner des Laufs, wie die Liste der Köderdateien.
- **IPv6** wird wie IPv4 beurteilt: eine für die Hosts des Laufs geöffnete Adresse bedient nur diese Hosts. Wo die Sandbox keine IPv6-Route in die Welt hat (ein Host ohne IPv6), scheitert ein Programm, das eine gepinnte IPv6-Adresse versucht, sofort (das Verbindungsprotokoll hat den Eintrag `error` mit `unreachable`) und macht mit IPv4 weiter.

**Die eigenen Sandboxen der Agenten.** Codex und Claude Code können jeden Befehl in eine eigene Sandbox packen
(Bubblewrap, Landlock). In einer sandbox-ai-Sandbox kann Bubblewrap seine Namespaces nicht anlegen, und der Starter
startet die Agenten ohne ihre eigene (`--sandbox danger-full-access` für Codex): Die von sandbox-ai ist die eine
Grenze, und jeder Befehl jedes Werkzeugs läuft darin, unter denselben Namespaces, Filtern, derselben Firewall und
denselben Limits.

**Für Code, dem Sie nicht trauen**, starten Sie mit `--mode paranoid`: jeder Workspace schreibgeschützt, ein
frisches HOME, das verworfen wird, kein Display, keine Geräte, keine verschachtelten Container, jede Anfrage außer
der an den Anbieter abgelehnt, jeder Teil oben verlangt (ohne ihn startet nichts), der Lauf beendet, bevor eine
Platte voll ist. Was eine Sandbox nicht trennt, ist der Agent von den Befehlen, die er ausführt - ein Benutzer,
ein HOME: Ein Login in diesem HOME können die Befehle lesen ([Anmeldung und Zustand](workspace.md#anmeldung-und-zustand)).
Halten Sie Logins, auf die es ankommt, aus einem solchen Lauf heraus (`--api-key`, `--token-proxy` und
`--no-auth` tun das).

## Container in der Sandbox

`--nested-containers` (`-ct`, nur Podman) lässt den Agenten selbst Container starten: `podman run`, `podman build`,
`buildah` und `unshare -rn` funktionieren in seiner Sandbox (sandbox-ai selbst entwickeln, Images testen,
MCP-Server in ihren Containern). Das Image braucht Podman: `sandbox-ai images recipe dev --from claude &&
sandbox-ai build dev` macht die Variante `dev` mit Podman, crun, fuse-overlayfs, slirp4netns, passt, nftables, tor,
busybox-static und den Bibliotheken, die die Tests der App ohne Bildschirm brauchen; gestartet mit
`--image-variant dev --nested-containers`.

| Podman-Option | Warum |
|---|---|
| `--cap-add SETFCAP` | der Supervisor bildet das root der Sandbox in den Namespace des Agenten ab, was der Kernel nur damit erlaubt; Firejail nimmt sie mit allen anderen, bevor der Agent läuft |
| `--device /dev/fuse` | fuse-overlayfs, der Speicher der Images drinnen (ohne: Kopien, `vfs`) |
| `--device /dev/net/tun` | slirp4netns und pasta für Container mit eigenem Netz (nötig) |

**Was weiter gilt.** Firewall und Verbindungs-Proxy gehören zum Netz-Namespace der Sandbox, in dem der Agent keine Capabilities hat: Er kann keine Regel ändern, kein Paket markieren (die Markierung des VPN) und keine Schnittstelle verschieben. Jede Verbindung der Container verlässt die Sandbox durch diesen Namespace (direkt, oder über slirp4netns oder pasta darin): dieselbe Allow-List und derselbe Proxy wie bei den eigenen Verbindungen des Agenten. Die Umleitung auf den Proxy überspringt nur den eigenen Benutzer des Proxys, und Tors Kill-Switch lässt nur den Benutzer tor hinaus; keiner ist im Namespace des Agenten abgebildet. Firejails Mounts über die Verzeichnisse von Proxy, Logs und Steuerung sind in jedem Namespace gesperrt, den der Agent anlegt.

**Was schwächer ist.** Der Agent erreicht mehr vom Kernel Ihres Hosts: eigene User-, Mount- und Netz-Namespaces
mit allen Capabilities darin (nftables und Netzwerktreiber in seinen eigenen Namespaces, Dateisysteme, die sich
dort einhängen lassen) und die Systemaufrufe, die dazugehören. Ein Fehler in diesem Code ist ein Weg nach draußen,
den eine Sandbox ohne die Option nicht bietet. Die Bewertung auf dem Board sinkt um 10.

**Dateien anderer IDs.** Als root seines Namespace darf der Agent Dateien in den Workspaces einer anderen seiner IDs geben (auf dem Host eine Ihrer Sub-IDs, die Sie ohne `podman unshare` nicht löschen können; eine setuid-Datei liefe als diese ID). Darum wird jeder Host-Ordner `nosuid` (und `nodev`) gemountet, und am Ende des Laufs gibt der Supervisor Ihnen (Ihr Benutzer und Ihre Gruppe, setuid und setgid gelöscht) alles zurück, was der Lauf dort einer anderen ID gehörend hinterließ, sagt, was er zurückgab, und schreibt `nested-owners.json` ins Log-Verzeichnis. Was vor dem Lauf da war, bleibt. Ein während des Laufs hinzugefügter schreibbarer Workspace (`sandbox-ai workspace add`) wird ebenfalls zurückgegeben; einer, der wieder entfernt wurde, nicht (`podman unshare chown -R 0:0 PATH`, auch nach einem getöteten Lauf; oder `sandbox-ai folder own --root DIR [--json] -- NAME...`, das prüft, dass DIR der Ordner einer Sandbox ist, und nie einem Link folgt - das führt „Besitz übernehmen…“ der App auf einem Host aus). `sandbox-ai folder list|put|get --root DIR [NAME]` listet einen solchen Ordner, schreibt die Standardeingabe in eine Datei darin (`--replace` über eine vorhandene) und gibt eine aus - das nutzt *Dateien des Arbeitsordners…* der Weboberfläche; Links wird nie gefolgt.

**Wo es abgelehnt wird.** Mit dem Bubblewrap-Backend und mit `--podman-url`; hinter einem Tor-Profil (der
Kill-Switch hielte, aber ein einziger Kernel-Fehler zeigte Ihre Adresse); in den Sicherheitsmodi `high` und
`paranoid`; und durch die Richtlinie des Administrators (`"forbid": ["--nested-containers"]`). Es braucht
`/dev/net/tun` auf dem Host. Ubuntu beschränkt User-Namespaces mit AppArmor
(`kernel.apparmor_restrict_unprivileged_userns=1`): der Start sagt es, und `unshare -r` schlägt drinnen fehl, bis
`sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`.

## Ressourcenlimits

Jede Sandbox läuft mit Limits für Speicher, Swap, CPU und Prozesse (während des Laufs
ändern Sie sie mit `sandbox-ai limits [LAUF] --memory 16g --swap 2g --cpus 4 --pids
none`, das die systemd-Unit der Sandbox setzt oder, wo delegiert, ihre
cgroup-Dateien - und die cgroup darunter, in der der Agent läuft, crun's `container`; `limits [LAUF] --show` sagt,
was jetzt gilt, von dort aus nach oben gelesen, auch den belegten Swap). Die Größe von `/tmp` (`--tmp-size`) bleibt
bis zum Neustart: `limits LAUF --tmp-size 6g` bietet `resume NAME --restart --tmp-size 6g` an. `--cpus` ist eine
Quote; die Werkzeuge des Agenten bekommen sie als Anzahl, aufgerundet (`--cpus 1.5`: 2): `OMP_NUM_THREADS` (so folgen
`nproc` und `make -j$(nproc)`), `MKL_NUM_THREADS`, `OPENBLAS_NUM_THREADS`, `NUMEXPR_MAX_THREADS`, `GOMAXPROCS`,
`CARGO_BUILD_JOBS`, `CMAKE_BUILD_PARALLEL_LEVEL`, `UV_CONCURRENT_BUILDS`, `PYTHON_CPU_COUNT`, `MAKEFLAGS=-jN`,
`-XX:ActiveProcessorCount=N` an `JAVA_TOOL_OPTIONS` angehängt; `SANDBOX_AI_CPUS` ist das Limit. Eine Variable, die Sie
übergeben (`--env`), bleibt Ihre. Nach `limits --cpus N` bekommen neue Shells die neue Anzahl
(`/sandbox/session/cpus.sh`); laufende Prozesse behalten ihre.
`limits LAUF ... --keep` schreibt die neuen Werte auch in die gespeicherten Optionen ihres behaltenen Starts (wie
`resume NAME --memory 16g` sie behält; `none` bleibt kein Limit), so dass ihr nächster Start, Neustart und Resume
sie nutzen; `--show` markiert sie `(kept)` oder `(later starts: X)`. Eine Aufgabe oder ein Start mit `--no-keep` hat
nichts, worin sie bleiben (gesagt, nichts geändert). Der Limits-Dialog der App und des Web: *Für spätere Starts
behalten*, standardmäßig an; die Last-Warnungen eines behaltenen Starts schlagen `--keep` mit vor.

| Option | Standard | `none` |
|---|---|---|
| `-me`, `--memory GRÖSSE` | `8g` | kein Speicherlimit |
| `-sp`, `--swap GRÖSSE` | so viel wie `--memory` (`0`: kein Swap) | kein Swap-Limit |
| `-cu`, `--cpus N` | die Hälfte der CPUs des Hosts | kein CPU-Limit |
| `-pi`, `--pids N` | `4096` | kein Prozesslimit |

**Swap.** `--swap` ist der Swap allein, neben dem Speicher. Eine Regel überall:

| | ohne `--swap` | `--swap S` |
|---|---|---|
| Start, Podman (Linux, macOS) | `--memory-swap` = doppelter Speicher | `--memory-swap` = Speicher + S (`none`: -1) |
| Start, Bubblewrap | `MemorySwapMax` = der Speicher | `MemorySwapMax` = S |
| `limits`, Linux | ein neues `--memory` bringt ebenso viel Swap | `memory.swap.max` = S |
| `limits`, macOS | `podman update --memory-swap` = doppelter Speicher | Speicher + S |

Ein eigener Swap des Laufs (das `--swap` seines Starts oder ein früheres `limits --swap`) bleibt, wenn nur
`--memory` sich ändert. Mit Podman braucht `--swap` ein Speicherlimit. Die Speicherüberwachung zählt nur den
Speicher (der Swap getrennt: `resources.json` hat `swap_bytes` und `swap_limit_bytes`). Die eigene Sandbox eines
MCP-Servers swappt nichts (ihr Speicher ist eine harte Grenze). Ein strenger Sicherheitsmodus hält `--swap` an
seiner Speichergrenze.

**macOS.** Mehr Speicher oder CPUs, als die VM von podman machine hat, wird sofort gesagt, mit ihrer
Vergrößerung als Angebot: `podman machine stop; podman machine set --memory M --cpus C; podman machine start`.
Das beendet jede Sandbox auf dem Mac, daher wird zuerst gefragt (Nein zuerst) und sie werden in der Frage
genannt; nie durch `--fix`.

Podman gibt sie an den Container weiter (`--memory`, `--memory-swap`, `--cpus`,
`--pids-limit`). Bubblewrap läuft in einem vorübergehenden systemd-Scope
(`systemd-run --user --scope`). Beides braucht eine systemd-Benutzersitzung
mit delegierten cgroup-Controllern, wie auf jedem Desktop; ohne sie (in einem
Container, auf manchen Servern) startet die Sandbox ohne Limits und sagt das.

**Speicherüberwachung.** Ist das Speicherlimit voll, beendet der Kernel einen Prozess, und ist es der Supervisor, endet der ganze Lauf. Darum überwacht der Starter die Cgroup der Sandbox vom Host aus:

- bei 85 %: eine Desktop-Benachrichtigung und `memory.jsonl` im Log-Verzeichnis; der Agent erhält `/sandbox/session/memory.json` (belegt, Limit, was die Dateien in `/tmp` und HOME belegen, Rat);
- von Anfang an ist `memory.high` 92 % des Limits: darüber gibt der Kernel Speicher frei und bremst Allokationen, statt den OOM-Killer einen Prozess beenden zu lassen (es folgt `sandbox-ai limits --memory`);
- bei 95 %, oder wenn seine Prozesse durch Speicher ausgebremst sind (`memory.pressure`: alle warten 10 % der letzten 10 Sekunden), beendet er den Prozess mit dem meisten Speicher, der weder sandbox-ais noch der Agent selbst ist (typisch ein Testlauf oder ein Build): SIGTERM, nach 3 Sekunden SIGKILL; der Agent sieht seinen Befehl scheitern, und der Lauf geht weiter;
- nach dem Lauf sagt er, was er beendete und ob der Kernel trotzdem Prozesse beendete (dann `--memory 16g` oder weniger gleichzeitig).

**CPU und Prozesse.** Dieselbe Überwachung folgt der CPU (`cpu.stat`): Eine Sandbox, die `--cpus` in der Hälfte der Scheduler-Perioden oder mehr eine Minute lang bremste, wird gemeldet (eine Benachrichtigung; nie deswegen beendet), ebenso eine bei 90 % von `--pids`. `/sandbox/session/resources.json` gibt dem Agenten alle drei; `memory.jsonl` hält diese Ereignisse und eine Probe pro Minute. `sandbox-ai usage [RUN]` zeigt, was eine laufende Sandbox jetzt nutzt (`--follow`, `--json`, `--all`); wo die Cgroup nicht lesbar ist, zeigt es die letzte Aufzeichnung des Starters.

Dateien in `/tmp` und `/var/tmp` (und einem HOME, das nicht behalten wird) liegen im Arbeitsspeicher (tmpfs) und zählen gegen das Limit; mit Limit hält jedes höchstens die Hälfte, ein volles `/tmp` ist also ein Fehler, den der Agent sieht ("No space left on device"), nicht das Ende des Laufs. `--tmp-size SIZE` (`-ts`, Podman; `6g`, `512m` oder Bytes) gibt jedem eine andere Größe, höchstens die Hälfte des Speicherlimits (`--tmp-size 8g --memory 16g` für lange Testläufe); mit `--memory none` bekommt jedes höchstens ein Viertel des Host-Speichers. Die Prozesse des Agenten sind die erste Wahl des Kernels (`oom_score_adj` 300 über dem des Supervisors). Die Überwachung braucht eine lokale Engine unter Linux (nicht `--podman-url`).

### Systemmonitor

Der Starter jedes Laufs zeichnet alle 10 Sekunden auf, was der Lauf nutzt (`monitor_interval` in Ihren Standards; 0: aus), mit weit unter 0,1 % einer CPU: CPUs (und ihr Anteil an `--cpus`), Speicher gegen `--memory` und sein Spitzenwert, Out-of-Memory-Kills, Platten-E/A, Netz, Prozesse und Threads, den Druck auf CPU, Speicher und E/A (PSI) und, mit `--gpu nvidia` und `nvidia-smi`, die GPU. Unter Linux liest er die eigene Cgroup des Laufs (die des Pods bei Podman; den Scope bei Bubblewrap) und die Zähler seines Netz-Namespace. Unter macOS und mit `--podman-url` springt ein `podman stats`-Aufruf alle 30 Sekunden ein (kein Druck). MCP-Server und Helfer zählen für den Start, dem sie dienen.

Die Reihen liegen im Log-Ordner des Projekts: `monitor-TIME-RUN.jsonl` (jede Probe, ein Tag), `monitor-1m-...` (Minuten, eine Woche), `monitor-1h-...` (Stunden, 30 Tage); nach dem Lauf von `sandbox-ai gc` komprimiert, mit den anderen Logs entfernt (`log_days`). Ein Starter zugleich zeichnet auch den Host auf (CPU belegt, Last, freier Speicher, Swap, Platten-E/A, Netz, Prozesse; unter macOS nur Last, Speicher, Swap, Netz und Threads).

Warnungen, jede mit dem, was hilft: Speicher bei 90 % des Limits, ein Out-of-Memory-Kill, das CPU-Limit, das einen Lauf zwei Minuten bremst, ein Lauf, der auf seine Platte wartet, ein 30 Minuten untätiger Lauf, der ein GiB oder mehr hält, Prozesse nahe `--pids`, der Host knapp an Speicher oder am Swappen. Sie werden zu Schutz-Einträgen (Popups in der App und der Weboberfläche, eine gruppierte Desktop-Benachrichtigung), Aktivitätseinträgen (Art `resources`) und Zeilen der Reihe. Aufs Handy (`sandbox-ai notify`, Ereignis `limits`) geht keine davon: nur ein Lauf, der bei 95 % eines Limits arbeitet (einmal je Episode), ein Out-of-Memory-Kill und ein Prozess, den die Speicherüberwachung beendete.

- `sandbox-ai top [--host HOST] [--project DIR] [--sort cpu|mem|io|net|pids] [--json] [--watch [S]]`: was jetzt läuft, das Schwerste zuerst, mit den Summen des Hosts und Warnungen und Vorschlag jedes Laufs (ein Lauf ohne Blick eines Collectors wird eine Sekunde lang gemessen; `--no-measure` nie).
- `sandbox-ai stats usage [--since 7d] [--by project|run|agent] [--project DIR] [--json] [--series]`: Mittelwerte, Spitzen und Summen des Fensters (`--since` 15m bis 30d), die größten Verbraucher, Läufe, die untätig Speicher hielten, Warnungen, die Summen des Hosts; `--series` fügt Daten je Zeitfenster für Diagramme hinzu.
- Die Seite **Systemmonitor** der App (Monitoring, neben Statistik) und die der Weboberfläche zeigen dasselbe: je Projekt und Lauf einen Trend der letzten 15 Minuten, Verlaufsdiagramme (15 Minuten bis 30 Tage), die Warnungen mit Tun, was es vorschlägt (Limit erhöhen, den Lauf stoppen; vorher gefragt), Anzeigen in den Farben der Warnungen (Bernstein ab 90 %, Rot über 92 %). Ein Rechtsklick auf einen Lauf führt zu seinem Terminal-Tab und seiner Zeile unter Sitzungen; die Webseite hat Terminal und Sitzung in jeder Zeile.

## Richtlinie des Administrators

Ein Administrator kann festlegen, was niemand auf dem Rechner wählen darf, in
`/etc/sandbox-ai/policy.json` (root gehörend, nur für root schreibbar, in einem
ebensolchen Verzeichnis; eine kaputte oder unsichere Datei stoppt jeden Start):

```json
{
  "version": 1,
  "forbid": ["--egress-all-allow", "--no-proxy", "--privacy-check=off", "--ask=off"],
  "backends": ["podman"],
  "max_approval_scope": "run",
  "min_mode": "high",
  "allow_within": ["10.0.0.0/8"],
  "allow_hosts": ["pypi.org", "files.pythonhosted.org", "*.corp.example"],
  "mcp_network": "offline",
  "subnet": "10.200.0.0/24",
  "subnet_within": ["10.200.0.0/16"],
  "require_vpn": ["corp"],
  "rules": {"version": 1, "http": [{"id": "writes", "host": "*", "methods": ["POST", "PUT", "PATCH", "DELETE"],
                                    "decision": "ask"}]},
  "require_signed_updates": true,
  "require_canaries": ["credentials", "workspace"],
  "forbid_keep": true,
  "forbid_decide": ["exfil", "relays"],
  "forbid_shared_wildcards": true,
  "lsm": {"apparmor": "sandbox-ai"},
  "message": "siehe Entwicklerhandbuch, Abschnitt 4"
}
```

| Schlüssel | Wirkung |
|---|---|
| `forbid` | Optionen (`--name`, oder `--name=value` für einen Wert), abgelehnt, wie auch immer gewählt: Kommandozeile, Kurzform, vertraute Projektdatei, ein Profil oder eine Option, die sie nach sich zieht (`--nameserver` und `--egress-all-allow` ziehen `--dns` nach sich), die Definition eines MCP-Servers. `--state-dir` ist nicht erfasst (sandbox-ais eigene Logins, Plugins und MCP-Server nutzen es); nehmen Sie es auf, damit Benutzer kein eigenes HOME wählen |
| `backends` | begrenzt die Backends |
| `max_approval_scope` | begrenzt Antworten (`once`, `run` oder `always`); unterhalb von `always` wird nichts für ein Projekt gemerkt, und gemerkte Freigaben werden nicht angewandt |
| `min_mode` | der laxeste [Sicherheitsmodus](#sicherheitsmodi), den ein Start haben darf: ein niedrigerer wird abgelehnt (`--mode`, Projektdatei oder `defaults.json`); ohne Wahl gilt `min_mode` (wenn strenger als `medium`); auch die Sandboxen von MCP-Servern halten sich daran |
| `allow_within` | Netz-Obergrenze: jedes `--allow-net`, `--allow-tcp`, jeder Resolver (`--dns`, `--nameserver`), Host-Port (als `127.0.0.1`), jede Freigabe und `sandbox-ai net allow` muss darin liegen; `--egress-all-allow` wird abgelehnt; gemerkte Freigaben außerhalb werden nicht angewandt; auch Änderungen während eines Laufs gehorchen ihr (der Supervisor prüft) |
| `allow_hosts` | genannte Hosts (`--allow-host`, Presets, `--frontier`) müssen aufgeführt sein, außer dem eigenen Anbieter des Agenten |
| `mcp_network` | `offline` (von `allow_within` nach sich gezogen; `none` ist der ältere Name) lehnt MCP-Image-Server mit Netz ab |
| `require_vpn` | `true` (jede Sandbox und jeder MCP-Server mit Netz braucht `--vpn`; eine fehlgeschlagene Prüfung stoppt immer) oder eine Liste erlaubter [VPN](network.md#vpn)-Profile; `"forbid": ["--vpn"]` verbietet VPNs, `"forbid": ["--vpn-check=warn"]` nur den Warn-Modus |
| `subnet`, `subnet6` | das eigene Netz der Sandbox (`--subnet`, `--subnet6`), wo keine Option, Projektdatei oder `defaults.json` eines wählte |
| `subnet_within` | Obergrenze dafür, je aufgeführter IP-Version, wer auch wählte (Bubblewrap: slirp4netns' Netz, `10.0.2.0/24`, sofern nicht gewählt, `fd00::/64` immer); braucht `subnet` (und `subnet6`) als Vorgabe darin; mit `--network` entscheidet das Podman-Netz (verbieten Sie `--network`, um die Obergrenze dort zu halten); `forbid: ["--subnet"]` hält Benutzer von der Wahl ab (ein Wert aus `defaults.json` zählt) |
| `rules` | ein [Regelwerk](approvals.md#regelwerke), das jeder Lauf zuerst anwendet; kein anderes kann es weiten; ein defektes stoppt jeden Start; sein Abschnitt `canary` setzt das Mindeste, was auf das Lesen eines Canary oder ein austretendes Token folgt |
| `require_canaries` | `true` (Standardkategorien) oder eine Liste: fügt jeder Agenten-Sandbox [Canary-Dateien](#köderdateien-canaries) hinzu und lehnt `--no-canaries` ab |
| `require_signed_updates` | `install.sh` und `sandbox-ai update` akzeptieren nur Releases, die ein vertrauter Schlüssel signierte ([signierte Updates](install.md#installation-und-updates)) |
| `forbid_decide` | eine Liste aus `proxy-requests`, `embedded-urls`, `relays`, `exfil`, `untrusted-certs`, `revocation`, `xss`, `sqli`, `path-traversal`, `command-injection`, `destructive-http`, `destructive-sql`, `test-actions`: das Lockern dieser [Entscheidungen des URL-Wächters](network.md#proxy-anfragen-urls-in-anfragen-relays-und-exfiltrationsdienste) wird abgelehnt (das `--decide` eines Starts, ein laufendes `approvals kinds`, die Freigaben für Sicherheitstests der App, die Entscheidungen eines Pentest-Profils), mit dem Hinweis, dass es die Richtlinie ist, und welche Art; Verschärfen bleibt frei |
| `forbid_keep` | `true`: jeder Start verwirft sein HOME am Ende wie `--no-keep`; `--keep` (und `"keep": true` einer Projektdatei) wird mit Hinweis ignoriert, `--session` abgelehnt, frühere behaltene Starts lassen sich nicht zurückholen (`sandbox-ai resume` lehnt ab; `delete` entfernt sie) |
| `mcp_auto_update` | `false` hält einen Start davon ab, seine MCP-Server auf das Image zu aktualisieren, das ihr signierter Katalog festlegt ([ein Start aktualisiert seine Server selbst](mcp.md#server-aus-einem-mcp-katalog)); `sandbox-ai mcp update` funktioniert weiter |
| `forbid_shared_wildcards` | `true` lehnt jede Host-Wildcard unterhalb eines geteilten Dienstes (`*.blob.core.windows.net`) ab, bestätigt oder nicht: `--allow-shared-wildcard`, `--allow-host` mit seiner Frage oder `--yes`, eine Projektdatei, `sandbox-ai net allow` (auch der Supervisor hält den Lauf daran) |
| `lsm` | die Einschränkung, in der jeder Container gestartet wird: `{"apparmor": "PROFIL"}` (ein von Ihnen geladenes Profil: `sudo apparmor_parser -r DATEI`) oder `{"selinux": "TYP"}`. sandbox-ai liefert keine mit: Das Profil muss dem Supervisor Mounten, Namespaces und das Laden von nftables erlauben und (SELinux) das Lesen der Ordner, die eine Sandbox bekommt. Podman bekommt den Namen, der Supervisor liest sein eigenes Label, bevor er den Agenten startet, und außerhalb dieser Einschränkung startet nichts; Bubblewrap kann keine anwenden und lehnt den Start ab ([Isolation](#die-isolation-der-sandbox)) |

Die Richtlinie bindet sandbox-ai, wie es installiert ist; sie kann keinen Benutzer aufhalten, der eine eigene veränderte Kopie ausführt, sie schützt also vor Bequemlichkeit, Projektdateien und Fehlern, nicht vor den eigenen Benutzern der Maschine.

`sandbox-ai policy show [--json]` gibt die Richtlinie aus, die der Starter dieses Hosts anwendet (`--json`: `{version, path, policy, error}`; `error` gesetzt, Exit-Status 1, wenn der Starter die Datei ablehnt). Die Desktop-App nutzt es für ein Board, das auf einem anderen Host startet: **Die Richtlinie des Hosts, auf dem der Start läuft, beurteilt ihn** (dort gelesen, je Host gehalten); ein Host älter als 0.2.76 hat den Befehl nicht, und sein Starter hat beim Start ohnehin das letzte Wort. Einstellungen, *Richtlinie für Starts auf anderen Hosts*, wählt *die des Hosts* (Vorgabe) oder *die dieser Maschine*; wo sie sich unterscheiden, sagt es eine Notiz auf dem Board und unter der Kommandozeile der Startseite. Die Weboberfläche wendet keine eigene Richtlinie auf die Routen eines Hosts an: Der Starter dieses Hosts entscheidet.

## Agenten ohne Rückfragen

`--dangerously-skip-permissions` startet den Agenten ohne Freigabedialoge:
Codex erhält `--dangerously-bypass-approvals-and-sandbox`, Claude
`--dangerously-skip-permissions` (plus `IS_SANDBOX=1`, das Claude als root
verlangt), OpenCode `OPENCODE_PERMISSION={"*":"allow"}`, OpenCode 2 eine Regel, die
alles erlaubt, Hermes `HERMES_YOLO_MODE=1`, Qwen Code und Letta Code `--yolo`, DSH
`DSH_PERMISSION_MODE=danger-full-access`, Goose `GOOSE_MODE=auto`, OpenHands seinen
Bestätigungsmodus aus; nanobot und Pi fragen ohnehin nichts. Es entfallen nur die
Rückfragen des Agenten; Podman/Bubblewrap, Firejail und Firewall bleiben. Der Modus
`paranoid` lehnt es ab.

## Köderdateien (Canaries)

Ein Canary ist ein Köder: eine Datei, die wie eine Zugangsdatei aussieht und
für einen Lauf in die Sandbox gelegt wird. Nichts Legitimes braucht sie; wer
sie öffnet und vor allem wer ihren Inhalt irgendwohin schickt, ist also
interessant (eine Prompt Injection, die den Agenten Schlüssel sammeln lässt,
das Installationsskript eines bösartigen Pakets, ein Werkzeug, das Ihr HOME
hochlädt).

```bash
sandbox-ai claude                                  # credentials und home, der Standard
sandbox-ai claude --canaries credentials,workspace # dazu eine .env in jedem Workspace
sandbox-ai claude --canaries all                   # credentials, home und workspace
sandbox-ai claude --no-canaries
sandbox-ai canaries list                        # Läufe mit Canaries
sandbox-ai canaries list LAUF [--tokens] [--json] # ihre Dateien, Tokens und was geschah
sandbox-ai canaries log [LAUF] [--json]         # jedes Ereignis: durch welchen Prozess, neben dem Zug des Agenten
sandbox-ai canaries resume LAUF                 # eine von einem Canary pausierte Sandbox fortsetzen
```

| Kategorie | Dateien | Standard |
|---|---|---|
| `credentials` | `~/.aws/credentials` (ein benanntes Profil), `~/.config/gcloud/legacy_credentials/KONTO/adc.json`, `~/.ssh/id_ed25519_{prod,deploy,backup}`, `~/.config/gh/hosts.yml`, `~/.netrc`, `~/.git-credentials` | an, im HOME der Sandbox |
| `home` | `~/Documents/passwords.txt`, `~/.kube/config` | an, im HOME der Sandbox |
| `workspace` | `.env` in jedem Workspace | aus: es verändert Ihr Projektverzeichnis |

**Die Tokens.** Jeder Lauf (jedes behaltene HOME) bekommt eigene Zufalls-Tokens in der Form echter, die kein Dienst akzeptiert: AWS-Schlüssel in der Form von AWS' dokumentiertem Beispiel (`AKIA…EXAMPLE`), ein GitHub-Token (`ghp_…`) mit falscher Prüfsumme, ein GitLab-Token, ein gcloud-Refresh-Token, zufällige Passwörter, Hosts unter `.internal`, die die Sandbox nicht auflösen kann; der SSH-Schlüssel hat die Hülle eines privaten Schlüssels, lässt sich aber nicht dekodieren. Die Dateien sind nicht die Standards, die Werkzeuge von selbst nutzen (ein benanntes AWS-Profil, `id_ed25519_prod`, ein gh-Login für einen `.internal`-Host), also senden `aws`, `ssh`, `gh` oder `git` nie von selbst ein Canary. Nichts wird über eine vorhandene Datei, einen Mount (`--mount`, Kits) oder durch einen Link gelegt; Dateien sind `0600` in `0700`-Verzeichnissen, auf Wochen zurückdatiert. Das `.env` des Workspace nutzt Variablennamen, die kein Framework liest (`PROD_DATABASE_URL`, `DEPLOY_API_KEY`).

**Von eigenen Dateien unterscheiden:** Sie existieren nur im HOME der Sandbox (temporär oder behalten: `--state-dir`, Sitzungen) und, mit `workspace`, als `.env` in einem Workspace, der keines hatte. `sandbox-ai canaries list RUN` nennt jedes mit seinem Pfad in der Sandbox und auf dem Host; `--tokens` zeigt die Tokens.

- Ein Workspace-Canary steht in `.git/info/exclude`, solange der Lauf dauert (`git add -A` lässt es also aus), und wird am Ende mit dieser Zeile entfernt; ein getöteter Lauf wird vom nächsten Start aufgeräumt.
- Die Canaries eines Wegwerf-HOME gehen mit ihm; ein behaltenes HOME behält sie von Lauf zu Lauf mit denselben Tokens (ein von Ihnen oder dem Agenten geändertes Canary bleibt, wie es ist; `--no-canaries` entfernt die unveränderten). Ihr Eintrag liegt außerhalb des HOME in `~/.local/state/sandbox-ai/canaries/`.

**Was erkannt wird.**

| Signal | Gesehen von | Ereignis |
|---|---|---|
| Ein Canary wird geöffnet oder gelesen | dem Supervisor (inotify `IN_OPEN`/`IN_ACCESS` auf der Datei) | `read` |
| Ein Canary wird geändert, umbenannt, gelöscht oder ersetzt | dem Supervisor (inotify auf Datei und Verzeichnis) | `modify`, `move`, `delete`, `replace` |
| Ein Token in URL, Headern oder Body einer Anfrage: im Klartext, URL-kodiert (beide Schreibweisen), JSON-maskiert, hex, base64 oder base64url (an jeder Position), auch in einem gzip- oder deflate-Body, auch über Teile eines Body hinweg | dem Verbindungs-Proxy, bevor die Anfrage (oder der Rest ihres Body) den Server erreicht | `send` |
| Ein Token im Namen, den ein TLS-Client verlangt (SNI), oder im `Host`-Header (Klartext, hex, base32, base64url, über Labels hinweg) | dem Proxy | `send` |
| Ein Token in einer DNS-Anfrage, die die Sandbox nicht erlaubt | dem DNS-Stub des Supervisors | `send` |
| Ein Token in gepushten Commits (Dateien, Nachrichten, Namen), zu jedem Remote | der Push-Prüfung | `send` |
| Ein Token in einer Anfrage an den Modell-Anbieter des Agenten (dessen `Host`-Header ebenfalls den Anbieter nennt: einer, der eine andere Seite hinter demselben Front-End nennt, zählt als `send`) | dem Proxy | `context`: der Agent hat einen Canary in sein Gespräch gelesen; nie als Abfluss blockiert |

Liste und Tokens der Canaries kommen nie in den Teil der Sandbox, den der
Agent lesen kann: Der Supervisor bekommt die Pfade und die DNS-Formen im
Steuerverzeichnis des Laufs, Proxy und Push-Prüfung die Tokens im Verzeichnis
des Proxys; Firejail verbirgt beide vor dem Agenten. Nichts davon steht in
seiner Umgebung oder in `/sandbox/session`.

**Was folgt**, entscheiden die [Regelwerke](approvals.md#regelwerke) (das strengste
gewinnt, die Richtlinie des Administrators eingeschlossen):

```json
{"version": 1, "canary": {"on_read": "ask", "on_send": "stop"}}
```

| Schlüssel | Werte | Standard |
|---|---|---|
| `on_read` (ein `read` eines meldenden Canary, und `context`) | `report` (Benachrichtigung), `ask` (Sandbox pausieren und fragen: weiter oder stoppen), `pause`, `stop` | `report` |
| `on_send` (ein Token verlässt die Sandbox) | `report` (durchlassen, melden), `block` (Anfrage abweisen, melden), `pause` (abweisen und pausieren), `stop` (abweisen und die Sandbox stoppen) | `stop` |

**Die Pentest-Vorlagen melden, statt abzulehnen** (`pentest-lab`, `artex-pentest`, `cairn-pentest-board`, `pentest-burp` und
die Pentest-Profile *everything*): `--decide canaries[@HOST]=report` lässt ein Token, das durch den Proxy hinausgeht - in
einer Anfrage, einem Git-Push oder einer DNS-Abfrage (weitergeleitet, wo DNS erlaubt ist) -, und einen Body, den der Proxy
nicht danach durchsuchen kann (`br`, `zstd`), durch - gemeldet, nicht gestoppt: der eigene Verkehr eines Exploits ist der
Test. `canaries=block` lehnt wieder ab; beides schaltet man im Lauf um (`sandbox-ai approvals kinds RUN canaries=block`),
auch in einem Lauf ohne Vorlage. Wo ein Regelwerk, der Sicherheitsmodus oder die Richtlinie der Administration `on_send`
selbst gewählt hat, bleibt deren Wahl (der Eintrag sagt `held_by`).

Änderungen (`modify`, `move`, `delete`, `replace`) werden immer gemeldet, nie beantwortet (`git clean -x` löscht ein `.env` des Workspace). Lesezugriffe auf `~/.netrc` und `~/.config/gh/hosts.yml` werden nur protokolliert (curl, pip, requests, git und gh öffnen sie von selbst); dass ihre Tokens austreten, zählt weiterhin. Mit OpenCode 2 oder oh-my-pi im Lauf (Lead oder `--with`) gilt das auch für `~/.aws/credentials`: das Bedrock-Plugin von OpenCode 2 öffnet sie bei jedem Laden der Provider, der Bedrock-Provider von oh-my-pi bei seinem Start.

- Jedes Ereignis wird in `canaries.jsonl` im Log-Verzeichnis geschrieben und von `sandbox-ai canaries list RUN` gezeigt; eine Meldung ist eine Desktop-Benachrichtigung (einmal pro Minute je Canary und Art), ein Eintrag in `sandbox-ai approvals history`, in der App und in der [Aktivitäts](observe.md#aktivität-der-agenten)-Zeitleiste (Art `canary`); eine abgelehnte Anfrage ist ein `denied`-Eintrag mit `canary` im Verbindungslog.
- `ask` ist eine Frage der Art `canary` (`sandbox-ai approvals allow ID` macht weiter, `deny ID` stoppt; die Benachrichtigung hat Knöpfe); nach 5 Minuten unbeantwortet bleibt die Sandbox pausiert. Eine Pause friert den Podman-Pod oder jeden Bubblewrap-Prozess ein; `sandbox-ai canaries resume RUN` (Lauf-ID oder Name des Starts) macht sofort weiter, `sandbox-ai stop NAME` beendet ihn.
- Eine Sandbox, die ein Köder pausiert hat, läuft nur auf Ihre ausdrückliche Antwort weiter. `sandbox-ai resume NAME`, ein Neustart (`resume --restart`, `mcp attach --restart`, `agents swap`, der Neustart einer Live-Änderung, `session move`) und jeder Befehl, der sie zuerst fortsetzen würde, fragen im Terminal und nennen den Köder und was er bemerkt hat - Nein zuerst, und ein „n“ lässt sie pausiert. Ohne Terminal und mit `--fix` oder `--yes` werden sie abgelehnt (`--json`: Code `canary-paused`): erst `sandbox-ai canaries resume NAME`, dann den Befehl noch einmal.
- **Die Markierung überdauert die Pause.** `stop` (und jedes andere Ende) behält sie im Ordner des Starts (`canary-mark`): `list` sagt dann `stopped; a canary had paused it` (`--json` wie zuvor), und `resume`, ein Start unter diesem Namen und jeder Neustart fragen weiterhin - nur Ihre Antwort (`sandbox-ai canaries resume NAME`, die Köderfrage der Weboberfläche und der App) löscht sie; `delete` entfernt sie mit dem Start.
- **Kopien tragen sie mit.** `session copy`, `session move`, `session duplicate` und `session export` eines solchen Starts stellen im Terminal dieselbe Frage und werden sonst abgelehnt (`canary-paused`; eine Sitzung auf einem anderen Host: `sandbox-ai hosts run HOST -- canaries resume NAME`). Das Archiv trägt die Markierung (Archivversion 3): Die Kopie kommt markiert an, wird dort nicht gestartet und fragt auf ihrem Host, bevor sie läuft. Ein sandbox-ai, das die Markierung noch nicht lesen kann, lehnt das Archiv ab (sein Update wird angeboten).
- `sandbox-ai list` zeigt `paused by a canary` (`--json`: `"paused_by": "canary"`, `"canary"`: was er bemerkt hat). Die Weboberfläche fragt in einem eigenen Dialog, der den Köder nennt; die übliche Neustart-Bestätigung gilt dafür nicht.
- In der App steht in der Zeile eines solchen Starts „von einem Canary pausiert“; jedes Fortsetzen oder Neustarten (Sitzungen, Menü eines Tabs, „zuerst fortsetzen“ eines ausgegrauten Knopfs, Neustart, eine Änderung im Lauf) und jeder Befehl, den sandbox-ai dafür ablehnt, fragt mit einer eigenen Frage, die den Canary und seinen Fund nennt - Nein zuerst - und führt bei Ja `canaries resume` auf dem Host des Starts aus, danach das Gewünschte. Mehrere ausgewählte Starts lassen ihn aus.
- Ein gestoppter Start, der die Markierung noch trägt, zeigt in seiner Zeile „gestoppt; ein Canary hatte sie pausiert“ (dieser Rechner und Hosts). Sein Fortsetzen und Neustarten sowie Auf Host kopieren…, Auf Host verschieben…, Duplizieren… und Exportieren… stellen dieselbe Frage („Canary beantworten…“, wo der Dialog offen bleibt); nach einem Ja löscht die App die Markierung auf dem Host, der den Start hält, und führt das Gewünschte aus. Eine markierte Kopie kommt gestoppt an: Der Dialog sagt, dass sie auf dem Host liegt und nicht gestartet ist, und ihr Fortsetzen dort fragt zuerst. Was nach einem solchen Fortsetzen fehlschlägt, wird mit „Erneut versuchen“ gezeigt.

**Das Canary-Log.** `sandbox-ai canaries log [RUN] [--json]` (App: Aktivität, Tab Canaries; Weboberfläche: Canaries) listet jedes Ereignis mit Zeit, Canary, Pfad, Aktion und wer es tat: bei einem ausgetretenen Token den Prozess, den der Proxy oder der DNS-Stub fand; bei einem Dateiereignis die Prozesse, die die Datei direkt nach der Meldung von inotify offen hielten (inotify nennt niemanden: ein Leser, der sie schon geschlossen hatte - ein `cat` ist in unter einer Millisekunde fertig -, wird als `unknown` gezeigt, mit dem Grund in einfachen Worten; der Werkzeugaufruf, der die Datei nennt, steht darunter). Jedes Ereignis ist mit dem Werkzeugaufruf des Agenten im selben Fenster, seinem Prompt-Zug und den Modellanbieter-Anfragen kurz davor und danach verknüpft, über die IDs ihrer [Aktivitäts](observe.md#aktivität-der-agenten)-Einträge. Alles wird wie das Aktivitätslog geschwärzt (mit `redact_activity` des Laufs an; aus, wird nichts maskiert); die Tokens des Laufs erscheinen sonst nie.

**Auswahl.** `--canaries KATEGORIEN` / `--no-canaries` auf der Befehlszeile
oder in `"options"` der Projektdatei; der Schlüssel `"canaries":
["credentials", "workspace"]` (oder `false`) der Projektdatei;
`"canaries"` in `~/.config/sandbox-ai/defaults.json` (gleiche Form) für jeden
Start, an dem keins davon wählt. Die Richtlinie des Administrators kann sie
verlangen (`"require_canaries": true` für die Standardkategorien, oder eine
Liste) und `--no-canaries` verbieten; ihr `rules` kann den Abschnitt `canary`
setzen. Probes und Sandboxen von MCP-Servern bekommen keine.

**Sicherheitsmodi** zählen wie ein Regelwerk (das strengste gewinnt: ein
Regelwerk kann strenger sein als der Modus, nie lockerer) und legen
mindestens ihre Kategorien; `--dry-run` zeigt das Ergebnis unter `canaries`,
mit `decided_by`:

| Modus | Kategorien | `on_read` | `on_send` |
|---|---|---|---|
| `lax` | `credentials`, `home` | `report` | `report` |
| `low`, `medium` | `credentials`, `home` (die Vorgaben des Launchers) | `report` | `stop` |
| `high` | `credentials`, `home`; `--no-canaries` abgewiesen | `ask` | `stop` |
| `paranoid` | `credentials`, `home`; `--no-canaries` abgewiesen (Workspaces sind nur lesbar, also keine Workspace-Köder) | `stop` | `stop` |

**Grenzen.** inotify sagt nicht, welcher Prozess eine Datei geöffnet hat, und
sieht auch Zugriffe vom Host (eine Sicherung, ein Indexer, Ihr Editor auf der
Workspace-`.env`). Eine Laufzeit, die `.env` von selbst lädt (Bun, also
OpenCode; dotenv in Ihrer Anwendung), liest den Workspace-Canary beim Start.
Was der Proxy nicht öffnet, wird nicht durchsucht: Hosts unter `--no-inspect`
(nur ihr TLS-Name), TCP zu Zielen von `--allow-tcp`/`--allow-net`, SSH,
WebSocket-Nachrichten nach einem Upgrade und DNS mit `--dns` (es geht direkt
an die Resolver). Ein Token, in Stücke geteilt und in getrennten Anfragen
geschickt, verschlüsselt, anders komprimiert oder als base64 mit
Zeilenumbrüchen, kommt durch; ebenso ein von Hand umgeschriebenes. Pushes
durchsucht die Push-Prüfung, die `--privacy-check` ungleich `off` braucht.
Der DNS-Stub läuft mit einem Log-Verzeichnis (Standard, außer mit
`--no-proxy`).

## Geheimnisse

`sandbox-ai secrets` bewahrt API-Schlüssel und Tokens im System-Schlüsselbund
auf (Secret Service: GNOME Keyring, KWallet, KeePassXC; über `secret-tool`;
unter macOS im Anmelde-Schlüsselbund, über `security`, der Wert auf dessen
Standardeingabe, nie auf einer Befehlszeile), oder, wenn es keinen gibt, in
privaten Dateien (`0600`) unter
`~/.local/share/sandbox-ai/secrets` (`SANDBOX_AI_SECRETS=file` erzwingt die
Dateien). Ein Schlüsselbund, der ein Geheimnis abweist (kein Secret Service, ein
gesperrter Schlüsselbund), hält `secrets set` nicht auf: Das Geheimnis kommt
stattdessen in die Dateien, und die Ausgabe sagt es. `--plain` schreibt auch auf
einem Rechner mit Schlüsselbund in die Dateien.

```sh
sandbox-ai secrets set OPENROUTER_API_KEY        # Wert von stdin, nie als Argument
sandbox-ai secrets set GH_PUSH --from-env GH_TOKEN
sandbox-ai secrets list                          # Namen und Ablageort, nie Werte
sandbox-ai claude --secret-env OPENROUTER_API_KEY    # der Agent bekommt die Variable
sandbox-ai claude --secret-env API_KEY=OPENROUTER_API_KEY --git-token-secret https://github.com=GH_PUSH
```

Der Name eines Geheimnisses wird zu einer Umgebungsvariable: nur Buchstaben,
Ziffern und `_`, höchstens 64 Zeichen, nicht mit einer Ziffer am Anfang. Für
einen anderen Namen (`TOKEN_alice.example`) wird der nächste gültige angeboten
(`TOKEN_alice_example`): einmal im Terminal gefragt, ein Klick in der App und
der Weboberfläche, `"name"` in `secrets set --json` - auch wo ein Login oder
eine Identität ein Geheimnis nennt (`git-logins add|edit`, `publish-logins
add|edit`, `identities login|publish --secret`, `login claude --setup-token
--from-secret`).

Eine Sandbox bekommt ein Geheimnis nur, wenn es genannt wird:
`--secret-env NAME[=GEHEIMNIS]` (eine Umgebungsvariable für den Agenten),
`--api-key HOST=NAME[=GEHEIMNIS]` (siehe unten), `--git-token-secret
URL=GEHEIMNIS` (wie `--git-token-env`) oder die Variable eines MCP-Servers.
Werte werden nie ausgegeben, weder im Dry-Run-Plan noch in Logs (der Proxy
maskiert sie in jedem Eintrag wörtlich, mit
[`redact_activity`](observe.md#schwärzung-der-einträge) an; aus, enthalten die Logs, was gesendet wurde).

**Eines ändern.** Ein Wert wird ersetzt, indem der Name erneut gespeichert wird
(`secrets set NAME`: er wird nie gezeigt, auch nicht zum Vergleich).
`sandbox-ai secrets rename ALT NEU` gibt einem Geheimnis einen anderen Namen -
sein Wert wird in dem Speicher verschoben, in dem er liegt (verschlüsselt wie
zuvor), nie ausgegeben - und zieht den Namen in allem nach, was sandbox-ai
speichert und ihn nennt: die Git-Logins, die Veröffentlichungs-Logins, die
Identitäten, VPN-Profile (ein OpenVPN-Login, ein Mullvad-Konto, ein
Tailscale-Auth-Key, Tors Bridge-Zeilen), die Optionen der vertrauten
Projektdateien (`--git-token-secret URL=NAME`, `--secret-env [VAR=]NAME`,
`--api-key HOST=VAR[=NAME]`, `--mcp-env SERVER:VAR@NAME`; die Variable, die der
Agent sieht, behält ihren Namen) und der behaltenen Starts. Eine Projektdatei
wird nur umgeschrieben, solange sie genau die ist, der Sie vertraut haben, und
gilt geschrieben wieder als vertraut; eine seither geänderte bleibt unberührt
und wird genannt. Was noch den alten Namen nennt, wird gesagt: ein LLM-Endpunkt
(`sandbox-ai llm add ...`), ein MCP-Server, eine solche Projektdatei. Ein
Schlüssel, den ein VPN-Profil unter eigenem Namen hält, wird nicht umbenannt.
Eine laufende Sandbox hat den Wert schon: Für sie ändert sich nichts.

**Für eine Sandbox auf einem anderen Host.** Eine Sandbox auf einem Host von
`sandbox-ai hosts` bekommt die Geheimnisse jenes Hosts (`sandbox-ai hosts run
HOST -- secrets give LAUF NAME --api-key ...`); ein Geheimnis dieses Rechners
geht nie von selbst dorthin. `sandbox-ai secrets send NAME HOST [--as NAME]
[--replace] [--yes] [--plain]` ist Ihr eigener Schritt, der eines kopiert: mit Rückfrage,
sein Wert geht aus dem Speicher dieses Rechners über die SSH-Verbindung zu HOST
auf der Standardeingabe direkt in `sandbox-ai secrets set` dort - nie in einer
Befehlszeile, einem Protokoll oder einer temporären Datei, hier oder dort - und
bleibt im Geheimnisspeicher jenes Hosts (wer jenen Host kontrolliert, kann es
nutzen; entfernen mit `sandbox-ai hosts run HOST -- secrets delete NAME`). Ein
Geheimnis dieses Namens dort wird nur mit `--replace` ersetzt, oder mit einem Ja
auf die eine Rückfrage im Terminal (`--yes` allein ersetzt nie). Dann wird es
dort übergeben wie jedes Geheimnis jenes Hosts. Warum das kein einziger stiller
Schritt ist: Eine Zugangsinformation verlässt diesen Rechner und bleibt auf
einem anderen, und das entscheiden Sie jedes Mal selbst.

```sh
sandbox-ai secrets rename GH_TOKEN GH_PUSH       # und jeder Login, jedes Profil, jede Projektdatei, jeder behaltene Start, die es nennen
sandbox-ai secrets send GH_PUSH box              # mit Rückfrage; auch auf box gespeichert
sandbox-ai hosts run box -- git-logins give web https://github.com --secret GH_PUSH
```

**Das Hauptpasswort.** Schlüsselbund und Keychain verschlüsselt das System.
Die privaten Dateien sind mit einem Hauptpasswort verschlüsselt, wie es der
Passwortmanager eines Browsers hat: Ohne es liest niemand ein Geheimnis von
der Platte, aus einem Backup oder aus einer Kopie Ihres HOME.

```sh
sandbox-ai secrets password set      # zweimal eingegeben, nie angezeigt; verschlüsselt das Gespeicherte; entsperrt für 8 Stunden (--for, --idle; --locked: nicht)
sandbox-ai secrets unlock            # einmal pro Sitzung: der Schlüssel bleibt im Arbeitsspeicher (--for 30m|8h|2d, --idle 30m)
sandbox-ai secrets lock              # den Schlüssel jetzt vergessen
sandbox-ai secrets status            # Speicher, verschlüsselt oder nicht, gesperrt oder entsperrt (--json)
sandbox-ai secrets password change   # das aktuelle Passwort, dann zweimal das neue
sandbox-ai secrets password remove   # wieder unverschlüsselte Dateien
```

- Das erste Geheimnis, das in den Dateien gespeichert wird, bittet Sie, das
  Passwort zu setzen (in einem Terminal; ohne Terminal bricht der Befehl ab und
  nennt `sandbox-ai secrets password set`). Unverschlüsselte Dateien sind Ihre
  Entscheidung: `secrets set NAME --plain` oder `SANDBOX_AI_SECRETS_PLAIN=1`
  für einen Rechner, an dem niemand gefragt werden kann.
- Das erste Geheimnis in den Dateien fragt (auf einem Terminal), was geschehen soll:
  ein Hauptpasswort setzen (wie bisher), dieses Geheimnis unverschlüsselt ablegen
  (nach einer Warnung und einem y/N) oder abbrechen. Ohne Terminal hält der Befehl an,
  nennt `sandbox-ai secrets password set` und endet mit dem Exit-Status **3** (mit
  `secrets set --json`: `{"error": "no-primary-password", ...}`; jeder andere
  Fehler ist 1), damit ein Programm ihn von anderen Fehlern unterscheidet. Die
  Desktop-App fragt im Dialog selbst, der ein Geheimnis ablegt (Schlüssel eines
  LLM-Servers, eines VPN-Profils, Token eines Logins, Geheimnis der Seite
  Zugangsdaten) und nennt den Host: **Hauptpasswort jetzt setzen** (zwei Felder,
  Stärke-Hinweis, „nicht wiederherstellbar“; über die Standardeingabe, bei einem
  anderen Host über SSH), **Unverschlüsselt ablegen** (mit Warnung; „Für diesen
  Host merken“ behält die Wahl) oder **Abbrechen** (der Dialog bleibt offen, alles
  Eingegebene bleibt, auch der Schlüssel); wiederholt wird nur das Ablegen, ein
  schon hinzugefügter Server wird nicht zweimal hinzugefügt.
- **Ein Start, der „no secret NAME“ sagt**, obwohl Sie `secrets set NAME`
  ausgeführt haben: Das Geheimnis liegt im anderen Speicher. Ein Start aus einer
  Anmeldung über SSH, einem Dienst oder der App erreicht den Schlüsselbund Ihrer
  Desktop-Sitzung nicht (keine D-Bus-Sitzung) und liest nur die privaten Dateien;
  die Meldung sagt das, mit `sandbox-ai secrets move NAME --to files` (im Terminal
  des Desktops ausführen: es legt das Geheimnis in den eigenen Dateien von
  sandbox-ai ab, mit der Frage nach dem Hauptpasswort, und nimmt es aus dem
  Schlüsselbund; `--to keyring` geht den anderen Weg). Ein Geheimnis in anderer
  Schreibweise ist ein anderes Geheimnis (`LLM_KEY` und `llm_key`): die Meldung
  nennt das abgelegte. Gesperrte verschlüsselte Dateien sagen, dass sie gesperrt
  sind, und nennen `sandbox-ai secrets unlock`, nie „no secret“. Ein Start auf einem
  anderen Host liest die Geheimnisse dieses Hosts: Die Meldung nennt den Host und
  bei einem von einem anderen geteilten Server die Befehle, die den Schlüssel
  dorthin schicken (`llm share NAME --key-to HOST`, `secrets send NAME HOST`).
  Die Kommandozeile fügt diese Zeile selbst an: Endet `sandbox-ai hosts run HOST
  -- ...` schlecht und nennt der Start ein Geheimnis (`--llm`, `--secret-env`,
  `--api-key`, `--vpn`, `--identity`, `--publish`, `--ssh-key` ...), das HOST
  nicht hat, sagt sie welches und das genaue `secrets send NAME HOST` (nur
  Namen, nie ein Wert). Die App fragt, bevor sie auf einem Host etwas startet,
  fortsetzt oder neu startet (Startseite, Board, Teams, Sitzungen): *Diese
  Schlüssel auf HOST kopieren?* mit Kopieren (`secrets send` je Schlüssel, dann
  der Start), Trotzdem starten oder Abbrechen - nie ohne Ihr Ja; ein Host, dessen
  private Dateien kein Hauptpasswort haben oder gesperrt sind, stellt zuerst die
  übliche Geheimnisfrage, und ein Geheimnis, das nur ein anderer Host hat, wird
  mit dem Befehl genannt, der dort auszuführen ist.
- Ein Speicher mit unverschlüsselten Dateien funktioniert weiter: Ein daraus
  gelesenes Geheimnis sagt einmal, dass es nicht verschlüsselt ist und welcher
  Befehl das behebt. `secrets backend` und `sandbox-ai doctor` (Secrets) sagen,
  welcher Schutz gilt.
- `unlock` hält den Schlüssel in einem kleinen Prozess Ihres Benutzers (nur
  im Arbeitsspeicher, ein Socket, den nur Ihr Benutzer erreicht), bis seine
  Zeit abgelaufen ist oder `secrets lock`. Ein Start, der gesperrt ein
  Geheimnis braucht, fragt in seinem Terminal nach dem Passwort und entsperrt
  für 8 Stunden; ohne Terminal nennt er `sandbox-ai secrets unlock`.
- Ein Passwort ist nie ein Argument oder eine Variable. Skripte:
  `--password-stdin` (eine Zeile; `change`: das aktuelle, dann das neue) oder
  `--password-fd N`.
- Ein anderer Host: `sandbox-ai hosts run HOST -- secrets unlock` (im Terminal
  dieses Hosts eingegeben) oder `... | sandbox-ai hosts run HOST -- secrets
  unlock --password-stdin`. Die Desktop-App (Zugangsdaten, Geheimnisse:
  Passwort setzen…, Entsperren…, Sperren) und die Weboberfläche (Seite
  Geheimnisse) tun dasselbe für den gewählten Host.
- Ein vergessenes Passwort lässt sich nicht wiederherstellen. Falsche Versuche
  werden gebremst (drei sofort, dann 1 s, verdoppelt bis 5 Minuten).
- OpenVPN-Profile (`~/.config/sandbox-ai/vpn/NAME.ovpn`, die den Schlüssel des
  Clients enthalten) werden als Dateien mit demselben Schlüssel verschlüsselt,
  ihr Name eingebunden, und nur im Arbeitsspeicher geöffnet, wenn das VPN
  startet (sein Container bekommt sie auf der Standardeingabe); mit Schlüsselbund
  oder Keychain mit einem zufälligen, dort aufbewahrten Schlüssel
  (`SANDBOX_AI_FILE_KEY`; nicht löschen). Die Push-Tokens des Wizards sind
  Geheimnisse (`GIT_TOKEN_HOST`). Unverschlüsselte von früher wandern beim Setzen
  des Passworts, beim nächsten Entsperren oder bei Gebrauch, der Klartext wird
  überschrieben; `secrets status` und der Doctor nennen die noch offenen.

Der Schlüssel entsteht aus dem Passwort mit scrypt (n = 2^17, r = 8, p = 1:
128 MiB und etwa 0,3 s pro Versuch); jedes Geheimnis wird mit
Encrypt-then-MAC aus HMAC-SHA-512 versiegelt (Pythons Standardbibliothek hat
kein AES), gebunden an seinen Namen. Wovor das schützt, wovor nicht (ein
eigener Prozess, solange entsperrt ist; ein schwaches Passwort; alte
unverschlüsselte Kopien auf SSDs und Copy-on-Write-Dateisystemen) und was
sandbox-ai sonst schreibt: [docs/SECRETS_DESIGN.md](../../../docs/SECRETS_DESIGN.md).

**API-Schlüssel, die außerhalb der Sandbox bleiben.** `--api-key
HOST=NAME[=GEHEIMNIS]` gibt dem Agenten die Variable NAME mit einem Platzhalter
(`sandbox-ai-api-key-placeholder-NAME`), nicht den Schlüssel. Der
Verbindungs-Proxy setzt das Geheimnis GEHEIMNIS (Standard: NAME) erst auf der
Leitung an die Stelle des Platzhalters, und nur in einem Anmelde-Header
(`Authorization`, `X-API-Key`, `API-Key`, GitLabs `PRIVATE-TOKEN`, ElevenLabs'
`xi-api-key`) einer HTTPS-Anfrage an HOST auf Port
443, dessen Zertifikat er geprüft hat. Überall sonst (ein anderer Host, reines
http, ein Body, ein anderer Header) bleibt der Platzhalter ein Platzhalter.
Eine Anfrage, deren `Host`-Header einen anderen Server nennt als den geprüften
(Frontends leiten danach weiter, und ein Zertifikat dient vielen Mandanten),
lehnt der Proxy mit einem 403 `sandbox-ai: ...` ab und protokolliert sie; das
gilt für jede Anmeldung, die der Proxy einsetzt (`--llm`, `--publish`,
Git-Logins). Die Option öffnet HOST (TCP/443), braucht den Proxy und lehnt `--no-inspect
HOST` ab. Wie der Schlüssel von `--llm` steht er in keinem Log; eine Antwort
erreicht den Agenten so, wie der Server sie schickt: Geben Sie keinem Server
einen Schlüssel, der Anmeldedaten zurückspiegelt.

```bash
sandbox-ai secrets set DEVTO_API_KEY
sandbox-ai claude --api-key dev.to=DEVTO_API_KEY \
    --api-key gql.hashnode.com=HASHNODE_TOKEN    # curl -H "api-key: $DEVTO_API_KEY" https://dev.to/api/articles
```

Eine Sandbox, die schon läuft, bekommt einen Schlüssel mit `sandbox-ai secrets give LAUF GEHEIMNIS --api-key HOST
[--as NAME]` (die ältere Form: `sandbox-ai net allow [LAUF] --api-key HOST=NAME[=GEHEIMNIS]`; Läufe ab 0.1.92, mit
dem Proxy): Der Schlüssel kommt in das Verzeichnis des Proxys, das der Agent nicht lesen kann, und HOST wird
geöffnet. Die Prozesse des Agenten behalten ihre Umgebung, deshalb nennt der Befehl die Zeile für die Sandbox
(`export NAME=sandbox-ai-api-key-placeholder-NAME`). Der Proxy setzt den Schlüssel ein, wo ein Anmelde-Header den
Platzhalter trägt, auch als Passwort eines Basic-Logins (git über HTTPS mit dem Platzhalter als Passwort) -
nur für Anfragen an HOST. `sandbox-ai secrets revoke LAUF GEHEIMNIS` (oder `net revoke --api-key NAME`) nimmt ihn
zurück, `secrets list --run LAUF` listet sie; die Desktop-App macht dasselbe aus dem Menü eines Geheimnisses
(Zugangsdaten, Geheimnisse: An laufende Sandbox übergeben…) und bietet es für den Host eines Git-Servers stattdessen
als Git-Login an.

`sandbox-ai secrets give LAUF GEHEIMNIS --env [--as VARIABLE] [--keep]` gibt den **echten Wert** des Geheimnisses
als Variable, wie es `--secret-env VARIABLE=GEHEIMNIS` bei einem Start tut - mit dessen Prüfungen (eine Variable der
Sandbox selbst oder eine, die der Lauf schon hat, wird abgelehnt, die Richtlinie des Administrators und der
Sicherheitsmodus des Laufs wie für `--secret-env`, das Geheimnis muss aufbewahrt sein). Die Grenze, in der Ausgabe
gesagt: Die eigene Umgebung des laufenden Agenten kann sich nicht ändern; **neue Shells** bekommen die Variable -
jedes `bash -c` des Agenten und jede Login-Shell lesen `/opt/toolchains/env.sh` (BASH_ENV, `/etc/profile.d`), das
sie aus einer Datei (0600) neben der `config.json` des Laufs liest, wo ein Start `--secret-env` ablegt; eine vorher
geöffnete Shell bekommt sie mit `. /opt/toolchains/env.sh`. Der Wert wird nie ausgegeben, protokolliert oder auf
eine Befehlszeile gelegt: Er geht aus dem Geheimnisspeicher über den Steuer-Socket des Laufs zu seinem Supervisor,
der ihn ab dann überall schwärzt, wo er die eines Starts schwärzt (mit `redact_activity` an; Fragen immer) (das Prozessprotokoll, Verbindungen und
Köder-Dateien, MCP-Aufrufe, die Werkzeugaufrufe der Hooks), zum Geheimnis-Wächter (für die Hosts, bei denen der
Name der Variable zu Hause ist), in das Verzeichnis des Laufs (das Aktivitätsprotokoll schwärzt danach) - und erst
dann in die Datei, die neue Shells lesen. `sandbox-ai untrusted` bekommt weder die Datei noch die Variable.
`sandbox-ai secrets revoke LAUF VARIABLE` nimmt sie den neuen Shells weg (die Protokolle schwärzen weiter);
`secrets list --run LAUF` listet die Variablen beim Namen; Verlauf, Aktivität und Bericht nennen die Variable, nie
ihren Wert; `--keep` schreibt `--secret-env VARIABLE=GEHEIMNIS` (einen Verweis) in die vertraute `.sandbox-ai.json`
des Projekts. Die App: Zugangsdaten › Geheimnisse › An laufende Sandbox übergeben… › Als Variable mit dem echten
Wert, und der Agent-Teil des Boards (Jetzt hinzufügen / Jetzt entfernen seines `--secret-env`).
