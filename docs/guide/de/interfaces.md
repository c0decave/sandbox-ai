# Weboberfläche und Desktop-App

[English](../interfaces.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Die zwei grafischen Wege zu arbeiten: die Weboberfläche und die Desktop-App.

**Auf dieser Seite**

- [Weboberfläche](#weboberfläche)
- [Desktop-App](#desktop-app)

**Auf einen Blick**

- **Desktop-App:** `sandbox-ai-app` (von `install.sh` installiert): Board, Sitzungen, Terminals, Freigaben, Dateien, Protokolle, MCP- und LLM-Server, Geheimnisse, Hosts und eine Hilfe mit Touren und kurzen Videos ([Desktop-App](#desktop-app)).
- **Weboberfläche:** `sandbox-ai web` bietet dasselbe im Browser, mit Passwort und TOTP; zuerst einen Benutzer anlegen mit `sandbox-ai web user add NAME` ([Weboberfläche](#weboberfläche)).
- **Beide** verwalten diesen Rechner und jeden Host von `sandbox-ai hosts` über SSH; jede Aktion ist ein `sandbox-ai`-Befehl, und die Sandboxen hängen von keiner der beiden ab.

## Weboberfläche

`sandbox-ai web` ist das Gegenstück der Desktop-App im Browser, mit denselben Farbschemata. Ein Dienst auf einer Maschine verwaltet sie und jeden Host von [`sandbox-ai hosts`](hosts.md#andere-hosts) über SSH.

- **Sitzungen:** in einem Terminal in der Seite verbinden, starten, pausieren, fortsetzen, stoppen, löschen (eine laufende: nach einer Frage erst gestoppt).
  - Während eine läuft: ihr Netz, Workspaces, Geräte und Ressourcenlimits (ein schreibbarer Workspace, ein Gerät oder ein erzwungenes Entfernen wird zuerst bestätigt).
  - *Sicherheitsmodus…* ändert den [Sicherheitsmodus](security.md#den-modus-einer-laufenden-sandbox-ändern-sandbox-ai-mode) während des Laufs oder mit einem Neustart: Was sofort gilt und was den Neustart braucht, wird zuerst gezeigt; ein laxerer Modus und ein Neustart werden zuerst bestätigt.
  - *Dateien des Arbeitsordners…* sieht den Arbeitsordner auf seinem Host durch: eine Datei herunter auf Ihren Rechner, eine hinauf (*Ersetzen*, wenn sie schon da ist), *Besitz übernehmen*.
  - *Sitzungsdateien…*, *Herunterladen…* speichert das Archiv der Sitzung auf Ihrem Rechner; *Eine Sitzung importieren…* nimmt ein Archiv Ihres Rechners. Dateien laufen als Datenstrom: bis 16 GiB und nie mehr, als die Platte des Dienstes frei hat (wird gesagt, bevor etwas gesendet wird).
- **Paketwächter:** die Liste bekannter bösartiger Pakete (Alter, Quelle, Einträge), *Jetzt aktualisieren*, ein Paket prüfen, die erlaubten Pakete, eigene Registries.
- **Prompts:** die Prompt-Bibliothek des Hosts: zeigen, speichern (*Ersetzen*, wenn der Name vergeben ist), löschen.
- **Weitere Seiten:** *Freigaben* (Abzeichen für offene Fragen), *Terminals*, *Doctor*, *Protokolle*, *LLM-Server* (*Für alle Hosts*), *VPN-Profile*, *Brücken*, *SSH-Sitzungen* (die Sitzungen des SSH-Proxys: auflisten und abspielen), *Kits*, *Canaries*, *Schutzmaßnahmen*, *Arbeitsordner-Prüfung*, *MCP-Werkzeug-Pins*, *Geheimnisse*, *Anmeldungen*, *Projekte*, *MCP-Server* (*Alle prüfen*, *Alle aktualisieren*), *Vorlagen*, *Teams*, *Images und Werkzeuge* (eine Karte Installieren), *Aktivität*, *Systemmonitor*, *Standards* (je Host: die Telemetrie der Agenten, der Sicherheitsmodus, die Köderdateien), *Hosts*, *Hilfe*.
- **Die Karte eines laufenden Starts:** *Agenten* (einen Agenten hinzufügen oder entfernen, *Ein Team daraus machen…*, *Mitglied hinzufügen…*), *Protokolle…*, *Sicherheitsmodus…*, seine Toolchains und in der Karte Netzwerk die Tabelle *Von ihrem Start* (was er erreichen darf, und warum).
- **Terminals** zeigt jeden Start, der auf dem Host läuft, gleich wie er begann (Terminal, Desktop-App, Seite, andere Maschine). Ein Klick verbindet einen Start in tmux (ein Tab je Start). Ein Start im Vordergrund (`--no-tmux`, eine Aufgabe, kein Terminal) hat nichts zum Verbinden; die Seite sagt, warum (`attach_why` in `list --json`). Ein Tab, dessen Verbindung endete (der Mac schlief, ein anderes Netz), hat *Erneut öffnen*.

```bash
sandbox-ai web user add admin      # ein Passwort (12+ Zeichen) und eine TOTP-App (die otpauth-URI wird einmal gezeigt)
sandbox-ai web vendor              # xterm.js für die Terminals (gepinnt, gegen sein SHA-512 geprüft; Terminals jetzt holen auf der Seite tut dasselbe)
sandbox-ai web serve               # https://127.0.0.1:8443/ (der Fingerabdruck des Zertifikats wird ausgegeben)
sandbox-ai web serve --listen 0.0.0.0:8443 --hostname box.lan   # aus Ihrem Netz erreichbar
```

| Befehl | Was er tut |
|---|---|
| `web user list` | zeigt die Logins |
| `web user reset NAME` | ein neues Passwort und TOTP-Geheimnis (eine Anmeldung, die es nicht gibt: nach einer Frage im Terminal angelegt) |
| `web user remove NAME` | löscht den Login (seine Sitzungen enden bei ihrer nächsten Anfrage) |
| `web user add`, `reset` mit `--stdin` | lesen das Passwort zweimal und den Code von der Standardeingabe (die App und die Hosts-Seite des Web tun das in einem Terminal) |
| `web cert` | gibt den SHA-256-Fingerabdruck des Zertifikats aus |
| `web cert --renew` | erzeugt ein neues Zertifikat (mit den Namen aus `--listen` und `--hostname`, wie `serve` es täte) |

In der Weboberfläche listet *Web-Anmeldungen…* jedes Hosts auf der Seite Hosts die Logins der Weboberfläche dieses Hosts, entfernt einen (nach Rückfrage) und legt einen an oder gibt ihm ein neues Passwort, in einem Terminal dort (Passwort und TOTP werden dort eingegeben, nie über die Seite).

`serve` sagt, wenn sein Zertifikat einen Namen, unter dem es jetzt erreichbar ist, nicht nennt (ein später hinzugefügtes `--hostname`), und nennt den Befehl.
Im Terminal bietet `serve` bei einer belegten Adresse (oder einem Port unter 1024, der nicht Ihrer ist) den nächsten freien Port an und macht weiter; `web serve` und `web user ...` machen eine für andere lesbare `users.json` nach einer Frage privat.

Sicherheit des Dienstes:

- **Nur HTTPS**, mit einem eigenen Zertifikat, beim ersten Start erzeugt (oder `--cert`/`--key`); `127.0.0.1`, solange `--listen` nichts anderes sagt. Von woanders lieber über einen SSH-Tunnel (`ssh -L 127.0.0.1:8443:127.0.0.1:8443 box`) oder einen eigenen Reverse Proxy.
- **Anmeldung: Passwort und TOTP.**
  - `web user add NAME --no-totp` legt eine Anmeldung nur mit Passwort an: Ihre Wahl, gewarnt beim Anlegen, in `web user list`, beim Start des Dienstes (lauter, wenn er über diese Maschine hinaus lauscht; im Terminal bietet `serve` die TOTP-App einmal an) und bei jeder Anmeldung, wo die Seite mit *TOTP-App hinzufügen…* eine einrichtet (noch einmal das Passwort, dann der Code der App); `web user reset NAME` ebenso.
  - Das Passwort liegt als scrypt-Hash in `~/.config/sandbox-ai/web/users.json` (0600); ein TOTP-Code gilt einmal.
  - Fehlversuche werden je Adresse sowie je Adresse und Benutzer langsamer (sich verdoppelnde Wartezeiten). Viele Fehlversuche für einen Benutzer bremsen jede Adresse, die erneut scheitert, sperren den Inhaber aber nie aus. Es zählt nur die Adresse der Verbindung (`X-Forwarded-For` wird nie gelesen).
- **Sitzungen** leben im Speicher: 30 Minuten ohne Nutzung (die eigenen Abfragen der Seite zählen nicht), höchstens 12 Stunden. Cookie: `__Host-`, `HttpOnly`, `Secure`, `SameSite=Strict`.
- **Jede Änderung** braucht das CSRF-Token der Sitzung, eine Anfrage derselben Herkunft und JSON; der `Host`-Header muss einer der Namen des Dienstes sein (kein DNS-Rebinding): `--listen` und `--hostname`, auf `0.0.0.0` außerdem der Name dieser Maschine, ihr `.local`-Name und jede ihrer Adressen, die ein Browser erreicht hat (der Browser eines Mac an der LAN-Adresse der Maschine braucht kein `--hostname`). Strenge Content Security Policy; Text vom Server wird nur als Text gezeigt.
- **Grenzen:** höchstens 64 Verbindungen zugleich (eine ohne Sitzung wird 10 Sekunden gehalten), höchstens 16 von einer Adresse (IPv6: ihr /64); TLS-Handshake, Anfragezeile und Header binnen 10 Sekunden ab dem ersten Byte, der Inhalt binnen 30. Eine an einer Grenze abgewiesene Verbindung steht im Audit-Log (`connection-refused`: ihre `address`, `why`, `counted_as`, wenn der Anteil ihrer Adresse der Grund war, `refused_since_last`) und in der Ausgabe des Dienstes, höchstens einmal pro Minute: die innerhalb der Minute abgewiesenen, wenn sie endet, und wenn der Dienst endet.
- **Jede Aktion ist ein sandbox-ai-Befehl**, jedes Argument einzeln gequotet, auf dieser Maschine oder über SSH: Der Browser kann keinen Shell-Befehl schicken. Terminals sind ein WebSocket in ein pty, in dem dort `sandbox-ai attach`, `sandbox-ai shell` oder ein Start läuft (`ssh -tt` für einen Host); den Tab schließen löst nur, der Start läuft weiter (der Tab einer Shell beendet diese Shell).
- **Ein Audit-Log** (`~/.local/state/sandbox-ai/web/audit.jsonl`) hält Anmeldungen, Fehlversuche, Änderungen und Terminals fest, ohne Geheimnisse.
- **Keine Sandbox erreicht ihn:** Der Launcher lehnt `--allow-host-port` für den Port eines laufenden Webdienstes ab.

`sandbox-ai defaults show|set|unset SCHLÜSSEL WERT` ändert `~/.config/sandbox-ai/defaults.json`, ohne sie zu bearbeiten (jeder Wert vom Launcher geprüft, bevor die Datei ersetzt wird); die Weboberfläche setzt die Standards anderer Hosts darüber.

## Desktop-App

[sandbox-ai-app](https://github.com/c0decave/sandbox-ai-app) ist ein grafisches Frontend (Python, Qt) für alles oben. Sie ruft nur `sandbox-ai`-Befehle auf und liest deren Dateien; die Sandboxen hängen nicht von ihr ab.

- Sandboxen mit jeder Option starten, die laufenden sehen, verfolgen, was ihre Agenten tun und ihre Verbindungen, Freigaben beantworten, ihr Netz ändern.
- MCP-Server, LLM-Server, Geheimnisse, Anmeldungen und Images verwalten.
- Dateien der Workspaces, des HOME und entfernter Systeme: ein Dateimanager über SSH/SFTP mit Editor und Markdown-Betrachter. Jede Seite kann diese Maschine oder einen Host zeigen, um Projektdaten dazwischen zu kopieren. Strg+Umschalt+F sucht unterhalb des Ordners einer Seite nach Namen mit Wildcards (`*.py`, `src/**/test_*.py`) und optional nach Inhalt, nie über einen Link, auch auf einem entfernten System über SFTP.
- Der Dateimanager teilt sich wie die Terminals: *Rechts teilen* (Strg+Umschalt+E) und *Unten teilen* (Strg+Umschalt+U) im Menü des Titels eines Bereichs (ein Klick darauf; gezogen verschiebt der Titel den Bereich) und in seinem Rechtsklick (*Bereich*) öffnen einen eigenen Dateimanager im Ordner dieses Bereichs - diese Maschine, der Ordner einer Sandbox oder ein entferntes System (eine gemeinsame Verbindung) - beliebig oft; Strg+Umschalt+W schließt ihn, Strg+Umschalt+P geht zum nächsten. Von Bereich zu Bereich gezogene Dateien werden kopiert (Umschalt: verschoben), F5/F6 gehen in den zuletzt benutzten Bereich. Die Bereiche ändern ihre Größe, werden verschoben und getauscht wie die der Terminals (die Linie dazwischen, der gezogene Titel, *Nach links/rechts/oben/unten verschieben*, *Tauschen mit…*), kommen in einen eigenen Tab oder ein eigenes Fenster und zurück (*Zurück in Dateien*); die beiden eigenen Bereiche der Seite lassen sich verschieben, bleiben aber.
- Eine im Dateimanager geöffnete Datei ist ein eigenes Fenster mit Minimieren- und Maximieren-Schaltflächen; *Andocken* (Strg+Umschalt+D, ein Doppelklick auf ihre Kopfzeile) legt sie in einen Tab unter den Bereichen - Text, Rückgängig-Verlauf und ungespeicherte Änderungen bleiben -, und *Abdocken* macht sie wieder zum Fenster, dort wo sie war.
- Die Projektdatei `.sandbox-ai.json` in einem eigenen Editor (*Projektdatei bearbeiten…*: Rechtsklick auf einen Terminals-Tab und auf eine Sitzungen-Zeile, der Dateimanager auf einem Ordner oder der Datei, Strg+Umschalt+J; auch auf dem Host einer Sitzung): Jeder Fehler wird beim Tippen dort unterstrichen, wo er steht - das JSON, dann die Schlüssel und jede Option, wie der Launcher sie liest (`sandbox-ai wizard check`) - Strg+Leertaste nach `--a` listet die Optionen ab `--a` mit Hilfe und einem Beispielwert (`sandbox-ai wizard options`), und nach dem Speichern bietet eine Leiste *Jetzt mit dieser Datei neu starten* (laufende Sitzung), *Jetzt starten* oder *Regeln neu laden* an.
- Terminals der Sandboxen, ein eigener Browser zum Anmelden bei Cloud-Abos und ein kurzes Video zu jeder Seite (auf Deutsch gesprochen, mit Untertiteln; Hilfe).
- Die Projekt-Tabs unter der Kopfzeile (*+* öffnet ein Projekt, eine Sitzung oder eine Sandbox) sind vorgegeben auf den Seiten Board, Statistik und Kits; auf den anderen Seiten fehlt die Zeile, und die Seite bekommt ihre Höhe, das aktuelle Projekt gilt dort weiter. Einstellungen > Fenster > *Projekt-Tabs auf diesen Seiten* (oder Ansicht > *Die Projekt-Tabs auf dieser Seite zeigen*) legt sie sofort auf jede Seite, *Die alten Seiten wiederherstellen* auf alle neun, auf denen sie vorher waren.

Installation: `install.sh` installiert sie mit sandbox-ai (aus einem Release oder aus einem Checkout mit `projects/sandbox-ai-app`) als Befehl `sandbox-ai-app` und Menüeintrag „sandbox-ai“.

- Sie braucht PySide6: Hat `python3` keines, legt der Installer `PySide6-Essentials` von PyPI in eine eigene Umgebung (`~/.local/share/sandbox-ai/app-env`), nie in das Python des Systems.
- Qt braucht die OpenGL/EGL-, xkbcommon- und fontconfig-Bibliotheken des Systems (Debian/Ubuntu: `libegl1 libgl1 libxkbcommon0 libfontconfig1`); der Befehl sagt es, wenn sie fehlen.
- Ihre Seiten: [projects/sandbox-ai-app/README.md](../../../projects/sandbox-ai-app/README.md).

```bash
./install.sh --from .                   # sandbox-ai und die App
sandbox-ai-app                          # starten (oder aus dem Menü); aus einem Terminal geht sie in den Hintergrund
sandbox-ai-app --foreground             # in diesem Terminal bleiben (--debug: auch Qts Debug-Ausgabe)
sandbox-ai-app --version                # Version und Ordner der App und das sandbox-ai, das sie lädt
sandbox-ai-app --operator web@lab       # das Operator-Fenster der Sandbox web auf dem Host lab (NAME[@HOST])
./install.sh --from . --no-app-terminal # ohne Terminal-Tabs (sie brauchen QtWebEngine und xterm.js)
./install.sh --from . --no-app-deps     # PySide6 nie herunterladen (python3-pyside6 der Distribution nutzen)
./install.sh --from . --no-app          # ohne die App
./sandbox-ai-app                        # aus einem Checkout, ohne Installation
```

**Eine App je Benutzer.** Nach einem Update ist die App, die noch läuft (offenes Fenster, Tray, Start beim Login), die ältere:

- Ein erneuter Start von `sandbox-ai-app` bittet sie zu beenden wie ihr eigenes Beenden (ihre Fragen; nicht angewandte Änderungen des Boards bleiben erhalten), und die neue Version startet.
- Bleibt sie (Sie behielten sie, oder sie endet nicht binnen 15 Sekunden) oder ist sie zu alt, um gebeten zu werden (vor 0.1.99), sagt der Start, welche Version läuft, von wo und wie man sie beendet (auch die Prozess-ID). Ein Start für das Tray (`--hidden`) übernimmt nie.
- Am Ende sagt `install.sh`, wenn eine App von Ihnen eine andere Version ausführt, wenn Ihr PATH zuerst die Befehle einer anderen Installation findet (eine Systeminstallation in `/usr/local/bin` vor `~/.local/bin`: beide Versionen, und wie man sie entfernt oder aktualisiert), wenn ein Befehlslink für eine fremde Datei ausgelassen wurde, und als root, wenn Ihre eigene Installation in `~/.local/share/sandbox-ai` bei ihrer Version bleibt.
- `sandbox-ai doctor` prüft den PATH auch (*Commands in PATH*). Hilfe > Info und die Version unten rechts nennen den Ordner, aus dem die App läuft.

**Board: eine Seite, zwei Ansichten.** *Board* ist ein Eintrag der Navigation und ein Start in zwei Ansichten (Schalter über der Seite: *Board* | *Experte*, F6; Strg+1 öffnet die zuletzt gewählte Ansicht, Strg+2 die Ansicht Board):

- *Board* (Vorgabe): der Start als Teile und Verbindungen mit ihren Eigenschaften, einem Sicherheitswert und Befunden.
- *Experte*: derselbe Start als Text: der Agent, jede Option des Launchers als Feld, die Argumente des Agenten und die ganze Kommandozeile (`sandbox-ai AGENT --option ... -- AGENT-ARGUMENTE`) in einem Feld, das sich bearbeiten lässt und in das man einfügen kann.

Wie die Ansichten ein Start bleiben:

- Eine Änderung in der einen ist sofort in der anderen. Eine getippte Kommandozeile wird als Ganzes übernommen, sobald sie sich so lesen lässt, wie eine Shell sie liest (auch Kurzoptionen): Jedes Teil behält seinen Platz, ein nötiges Teil kommt hinzu, ein Ordner, Mount, MCP-Server oder Service, den sie nicht mehr nennt, geht.
- Eine Zeile, die sich nicht lesen lässt (Anführungszeichen nicht geschlossen, kein Agent, unbekannte Option, Option ohne Wert), ändert nichts und sagt unter dem Feld, warum; dort steht auch das Urteil des Launchers aus dem Dry-Run im Hintergrund.
- Optionen, die kein Teil darstellt (Sicherheitsmodus, Canaries, der Name einer Sitzung, Checkpoints, eine Vorlage, ein Token einer anderen Version), stehen auf dem Teil *Weitere Optionen*, so ist `argv -> Board -> argv` dieselbe Zeile (Reihenfolge des Parsers; Weitere Optionen zuletzt).
- Beim Umschalten geht nichts verloren; *Rückgängig* und *Wiederholen* sind ein Verlauf; *Start*, *Probelauf*, *Befehl kopieren* gehen in beiden; die Ansicht bleibt erhalten (`start_view` in der `state.json` der App; eine neue Installation öffnet das Board).
- *Fortsetzen mit…* (Sitzungen) hat *Auf der Seite Board…*: der ganze Start der Sitzung mit dem, was der Dialog hinzufügt, zum Ansehen, Ändern und Starten als neuer Start.
- *Auf dem Board zeigen* (Sitzungen, das Menü eines Terminal-Tabs) öffnet das Board auf dem Tab und Projekt dieser Sitzung, ihr Teil Agent gewählt.

**Aktives Board** einer Sitzung, die läuft (oder pausiert ist): womit sie jetzt läuft (die Optionen ihres Starts, wie ihr Lauf sie festhielt, mit dem, was seitdem hinzukam oder herausgenommen wurde: `sandbox-ai session parts NAME`), unter dem Banner *Aktives Board von NAME: womit diese Sitzung jetzt läuft (gestartet HH:MM, seitdem N Änderungen)*.

- Weicht das gespeicherte Board des Projekts ab, sagt das Banner, was nur in der Sitzung und was nur auf dem gespeicherten Board ist; *Gespeichertes Board zeigen* und *Aktives Board zeigen* wechseln zwischen beiden.
- Eine Änderung am aktiven Board ist, was die Live-Teile daraus machen (*Jetzt hinzufügen*, *Jetzt entfernen*, ein Neustart). In die Projektdatei wird nichts geschrieben, solange Sie nicht speichern, und Speichern sagt es.
- Endet die Sitzung, sagt das Banner es, und das Board bleibt als das, womit sie lief.
- Ein Lauf eines älteren sandbox-ai hielt keine Startoptionen fest: Die gespeicherten Optionen seiner Sitzung stehen dafür, im Banner gesagt.
- Die Weboberfläche hat kein Board: Ihr Formular *Neuer Start* ist die Textansicht (Agent, Modell, Vorlage und die Optionen wie auf einer Kommandozeile).

**Listen und Hinweise:**

- Jede Liste hat ein Rechtsklick-Menü mit den Befehlen ihrer Seite für die gewählten Zeilen.
- Was nur sagt, dass etwas erledigt ist, ist ein kurzer Hinweis, der von selbst verblasst; Fehler, Entscheidungen und Fragen bleiben Dialoge (Einstellungen > Fenster > *Kurze Hinweise anzeigen*, vorgegeben an).
- Einleitungen und Hinweise der Seiten zeigt die App nur mit Einstellungen > Darstellung > *Erklärungen anzeigen* (vorgegeben aus); Warnungen, Fehler und Statuszeilen sind immer zu sehen.
- Das Protokollfenster unten auf jeder Seite sagt, was die App tat und warum; zu ihm, `app.log` und *Für einen Fehlerbericht kopieren* siehe [Fehlersuche](troubleshooting.md#fehlersuche).

***Sitzungen*** hat zwei Tabs, *Sitzungen* (der Baum der Starts) und *Zeitpläne* (die geplanten Läufe); der gezeigte Tab bleibt erhalten.

- Die Aktionen für den gewählten Start sind zwei Reihen von Symbolen über dem Baum, *Sitzung* und darunter *Während sie läuft*; Zeigen zeigt Namen und Wirkung. Einstellungen > Darstellung > *Beschriftungen der Schaltflächen neben den Symbolen zeigen* (vorgegeben aus) zeigt die Namen.
- Das Rechtsklick-Menü behält die Namen, gruppiert: die Wege zu ihr (*Auf dem Board zeigen*, *Operator-Modus*, Verbinden, Shell), ihr Lauf (Fortsetzen, Pausieren, Stoppen, *Kill-Switch*, *Sicherheitsmodus*), dann die Untermenüs *Netzwerk*, *Hinzufügen…* und *Entfernen…* (MCP-Server, Skills/Plugins, Toolchain, Workspace, Gerät), *Agenten*, *Einsehen* (Checkpoints, Gedächtnis, Dateien, Verlauf, Bericht, *Protokolle*, *Im Dateimanager öffnen*), *Kopieren, verschieben, exportieren* und *Verwalten*.
- Jede Auswahlliste, die Sitzungen, Sandboxes oder Läufe zeigt (*Sandbox* der Freigaben, Aktivität, Datenverkehr, Protokolle, Canaries, die Dialoge *An eine laufende Sandbox geben*, *Anhängen an…*, Bridges, die Sandbox-Ordner des Dateimanagers), zeigt zuerst, was läuft oder pausiert, von A bis Z ohne Rücksicht auf Groß- und Kleinschreibung, dann eine Trennlinie, dann die gestoppten von A bis Z; die Auswahl bleibt, wenn sich die Liste ändert.
- Aufgeklappt unter einem laufenden (oder pausierten) Start ist jeder Teil, der für ihn läuft, eine eigene Zeile: der Container des Agenten, der Verbindungs-Proxy, ein VPN oder Tor, der Browser der Sandbox, Cairn (sein Port auf dem Loopback der Sandbox), ARTEX, Dienste, Toolchains, Kits, Workspaces, Geräte, der LLM-Server, der Bildschirm, neben seinen MCP-Servern, Helfern und Agenten. Jeder hat Symbol, eine kurze Angabe und seinen Zustand, wie sein Host ihn meldet (`sandbox-ai session parts NAME`: der Eintrag seines Laufs und die Container seines Pods).
  - Ein Teil, den die Optionen nennen und der nicht läuft, sagt *läuft nicht*; einer, der läuft und den keine Option nennt, steht in der Warnfarbe.
  - Sein Rechtsklick-Menü hat, was seine Art anderswo hat, und *Auf dem Board zeigen* (wählt diesen Teil auf dem aktiven Board); die Kopfzeile des Operator-Fensters nennt die Teile auch.
  - Im Terminal: `sandbox-ai session parts NAME` („Runs for it now:“).
- Die Seite der Starts der Weboberfläche hat dasselbe: die Tabs *Sitzungen* und *Zeitpläne* (die eines Hosts; bei allen Hosts die Starts), dieselben Symbole mit Tooltips, *Beschriftungen der Schaltflächen neben den Symbolen zeigen* (im Browser gemerkt) und *Teile…* eines laufenden Starts.

**Operator-Modus: ein Fenster für eine Sandbox.** Öffnen aus einem Start unter *Sitzungen* (Knopf und Rechtsklick-Menü), dem Menü eines Terminal-Tabs, dem Agenten-Teil des Boards, dem Tray oder mit `sandbox-ai-app --operator NAME[@HOST]`. Ein Fenster je Sandbox, mehrere zugleich (eines pro Monitor); das Hauptfenster läuft daneben weiter. Nichts in einem Fenster gehört zu einer anderen Sandbox, und es zu schließen hält die Sandbox nie an.

- **Kopf:** die Sandbox, ihr Host, Agent und Sicherheitsmodus; eine Leiste mit ihren Fragen, ein Menü *Anordnung*, *Sicherheitsmodus*, ihr *Kill-Switch* und das *Notaus* (jede Sandbox, Strg+Umschalt+X). Pausiert oder gestoppt steht *Fortsetzen* auch in der Leiste.
- **Aufklappbare Abschnitte links:**
  - *Agenten*: die Leitung, ihre Begleiter (`--with`), Helfer, Teammitglieder, mit *Agent hinzufügen…*, *Ein Team daraus machen…*, *Mitglied hinzufügen…*, *Mitglied entfernen…* und einer Aufgabe an alle.
  - *Dateien* (Dateimanager, eine Shell) und *Netzwerk* (was sie erreichen darf, *Was abgelehnt wurde* mit *Für diesen Lauf erlauben*).
  - *Freigaben* und *Browser*.
  - *Sicherheit*: ihr Modus, Kill-Switch, Schutzmaßnahmen und Canary-Alarme.
  - *Ressourcen* (Hinzufügen…/Entfernen… und Limits wie unter Sitzungen) und *Monitoring* (Verbindungslog, Diagramme, *Protokolle*: Supervisor, Launcher, MCP-Aufrufe, Ablehnungen, Freigaben).
  - *Sitzung & Belege*: *Pausieren*, *Fortsetzen*, *Stoppen…*, Checkpoints, Bericht, Gedächtnis, Dateien, Verlauf, Export.
- **Arbeitsbereich:** Bereiche, die Sie ziehen, teilen, als Tabs stapeln und lösen: das Terminal eines Agenten mit einem Aufgabenfeld (in das Terminal der Leitung getippt, als Einmal-Lauf eines Begleiters, als Aufgabe eines Mitglieds auf dem Teambrett), eine Shell, ihr Browser, der Dateimanager nur auf ihren Ordnern, was sie erreichen darf (Zurücknehmen…, Taint aufheben…), ihre offenen Fragen (Strg+Eingabe, Strg+Umschalt+Eingabe, Strg+Umschalt+A und Entf antworten dort), ihr Verbindungslog und Diagramme zu CPU, Speicher, Platte und Netzwerk. Ein Terminal, dessen Befehl endete, hat *Erneut anhängen*.
- **Anordnungen** und aufgeklappte Abschnitte werden pro Sandbox gemerkt; *Anordnung* hat vier fertige (*Agent + Shell*, *Agent + Browser*, *Analyse: Agent + Dateien + Netzwerk*, *Team: alle Agenten*) und listet jeden Bereich, auch einen geschlossenen, um ihn zurückzuholen.
- **Tastatur:** Zuerst hat das Terminal des Agenten die Tasten; Alt+Q (macOS: Control+Q) führt zu ihren Fragen, auch aus seinem Terminal (Eingabe erlaubt einmal, Entf lehnt ab; wartet keine mehr, gehen die Tasten zurück); Strg+Tab und Strg+Umschalt+Tab wechseln zwischen Bereichen; F1 zeigt ihre Hilfe. Eine neue Frage öffnet ihren Bereich unter den anderen, verdeckt nichts und nimmt keine Tasten.
- **Einen Agenten hinzufügen:** *Agent hinzufügen…* sagt je Agent, ob er jetzt, nur mit einem Neustart oder warum nicht dazukommen kann.
  - *In dieser Sandbox* läuft er live im selben Container mit denselben Regeln, demselben Arbeitsordner, Proxy und denselben Freigaben und muss in ihrem Image sein; ist er es nicht, bietet das Fenster einen Neustart mit ihm an (`sandbox-ai agents add NAME AGENT --restart`, vorher gefragt).
  - Vor einem Live-Hinzufügen werden die Hosts genannt, die er öffnet, und er kommt erst nach Ihrem Ja dazu.
  - *Als Helfer* bekommt er eine eigene Sandbox (`sandbox-ai agents add NAME AGENT --helper`, vorher gefragt).
  - *An alle senden* nennt seine Empfänger, bevor es sendet.
- **Andere Hosts:** ihre Sandboxen gehen genauso über SSH; was das sandbox-ai eines Hosts noch nicht kann, ist ausgegraut mit "bitte aktualisieren".

**Die Startanimation.** Einstellungen > Darstellung > *Intro-Animation*: *Bei jedem Start eine andere* (vorgegeben, nie zweimal dieselbe hintereinander), *Klassisch*, *Glaswürfel*, *Nachtstadt* oder *Tresor*; Hilfe > Videos > *Intro noch einmal ansehen* spielt die nächste.

**Hilfeseiten.** Das Menü Hilfe hat *Touren* (*Bereichs-Touren*, *Touren durch eine Aufgabe*) und *Videos*. Jeder Abschnitt folgt demselben Muster:

- Ein Satz, wofür er da ist; ein Bildschirmfoto seiner Seite mit nummerierten Markierungen, deren Pfeile auf die echten Bedienelemente zeigen (bei Bedarf aus Ihrem eigenen Fenster, Farbschema, Ihrer Sprache und Ihren Schriften gemacht; nichts gespeichert oder mitgeliefert).
- Eine Legende mit *Zeigen* (zeigt die Seite und umrandet das Bedienelement, wie es seine Tour tut); „Wie mache ich…“ in kurzen nummerierten Schritten mit jedem Befehl als Block zum Kopieren; die Einzelheiten darunter zugeklappt.
- Text in Atkinson Hyperlegible Next, etwa 1,2-mal so groß wie die Schrift der App, 1,5-facher Zeilenabstand, höchstens etwa 78 Zeichen je Zeile, mittig; Befehle in Atkinson Hyperlegible Mono; jedes Farbpaar hält den Kontrast von WCAG AA.
- Einstellungen > Darstellung > *Schrift zum Lesen* setzt eine Leseschrift sofort auf alle Texte der App und die Hilfe: Atkinson Hyperlegible Next (leicht zu unterscheiden), OpenDyslexic (für Legasthenie) oder Lexend (weite Abstände); Terminals, Code und Protokolle behalten die Festbreitenschrift.
- Die Schriften kommen mit der App (etwa 770 KB, SIL Open Font License; vor dem Laden gegen ihr SHA-256 geprüft, die Schrift des Farbschemas, wenn eine Datei fehlt). Die Weboberfläche hat dasselbe Muster der Hilfe und dieselbe *Schrift zum Lesen* in ihrem Bereich Schriften, aus ihrem eigenen Ordner (etwa 380 KB woff2). Siehe [THIRD-PARTY.md](../../../THIRD-PARTY.md).
