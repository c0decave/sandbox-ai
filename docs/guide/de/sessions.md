# Sitzungen und Projekt-Setup

[English](../sessions.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Namen, Lösen, Behalten und Fortsetzen eines Starts; tmux-Modus; Projektkonfiguration und Assistent.

**Auf dieser Seite**

- [Jeder Start: Namen, lösen, aufbewahren, fortsetzen](#jeder-start-namen-lösen-aufbewahren-fortsetzen)
  - [Wie Sitzungen erkannt werden](#wie-sitzungen-erkannt-werden)
  - [Speicherplatz: was sandbox-ai aufbewahrt, und gc](#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc)
  - [Zu einer laufenden Sandbox hinzufügen](#zu-einer-laufenden-sandbox-hinzufügen)
- [tmux-Modus](#tmux-modus)
- [Projektkonfiguration und Wizard](#projektkonfiguration-und-wizard)

**Auf einen Blick**

- **Jeder Start hat einen Namen** und steht in `sandbox-ai list`; Ctrl-b d (oder das Schließen des Terminals) löst ihn, der Agent arbeitet weiter, `sandbox-ai attach NAME` geht wieder hinein.
- **Anhalten und fortsetzen:** `sandbox-ai stop NAME` beendet einen Start, behält aber sein HOME und seine Optionen; `sandbox-ai resume NAME` holt ihn zurück, und der Agent setzt seine Unterhaltung fort. `sandbox-ai delete NAME` entfernt ihn (im Terminal einmal gefragt - ein laufender wird nach eigener Frage zuerst angehalten; `--yes` im Skript).
- **Was einem Fortsetzen fehlt:** `sandbox-ai resume NAME --fix-plan` gibt es als JSON aus (wie `--fix-plan` eines Starts, mit den Optionen des Fortsetzens; nichts wird gemacht oder gestartet). App und Weboberfläche fragen vor dem Fortsetzen einmal, beheben es auf diesem Host und setzen dann fort.
- **Eine Sitzung, die nicht läuft:** `attach`, `shell` und die Live-Befehle (`net`, `mode`, `workspace add`, `toolchain attach` …) fragen im Terminal einmal, setzen sie fort oder starten sie und machen dann weiter; `--fix` antwortet ohne Terminal mit Ja, `--json` nennt die Wörter, die sie starten. Dasselbe für eine pausierte Sandbox (`browser`, `tor`, `kits`, `mcp start`, `bridge`, `secrets`, `usage`, `net show`). Ein Start unter dem Namen einer pausierten Sitzung setzt diese fort.
- **Von einem Köder pausiert:** `list` zeigt `paused by a canary` (`--json`: `paused_by`, `canary`). Fortsetzen oder Neustarten ist Ihre ausdrückliche Antwort: eine Terminalfrage, die den Köder nennt (Nein zuerst), oder `sandbox-ai canaries resume NAME`; nie `--fix`, `--yes` oder ein Skript (`canary-paused`). `stop` und `delete` beenden sie wie immer; nach einem `stop` bleibt die Markierung (`stopped; a canary had paused it`), und das nächste `resume` fragt weiterhin. Kopieren, Verschieben, Duplizieren und Exportieren stellen dieselbe Frage, und die Kopie kommt markiert an. Die pausierte Sitzung setzt das nie fort: das tut nur die Köder-Antwort. `session new-from` und `session copy --config-only` nehmen nur ihre Einstellungen (kein Gespräch, kein HOME): eine Zeile sagt, dass ein Köder die Quelle pausiert hatte, und mit `--start` kommt die Frage vor dem Start. Siehe [Köderdateien](security.md#köderdateien-canaries).
- **Nur ein Neustart bringt es:** Ein Live-Anhängen, das einen neuen Start braucht, fragt „jetzt neu starten?“ (Nein zuerst) und startet gleich dort neu; ein aufbewahrter Start, dessen Ordner fehlt, bietet an, ihn leer neu anzulegen.
- **Ein neueres Image:** Eine laufende Sitzung behält das Image, mit dem sie startete; sie wird nie ungefragt neu gestartet. Sobald ihr Image neu gebaut ist (der Update-Timer, `outdated --update`, das einmal fragt, ob sie neu starten), sagt `list` „runs on an older image“ (`older_image` in `--json`), und `sandbox-ai resume NAME --restart` nimmt das neue; App und Weboberfläche haben **Damit neu starten** (die Pause eines Canary wird zuerst erfragt).
- **`session import` fragt** im Terminal, wenn es eine Sitzung dieses Namens hier schon gibt (ersetzen oder ein anderer Name) oder der Pfad ihres Workspace hier fehlt (der Ordner, in dem er hier liegt); für Skripte: `--replace`, `--as NAME`, `--map WORKSPACE=FOLDER`.
- **Ein Ordner, der sich mit dem Workspace überschneidet,** wird von `workspace add` auch für einen angehaltenen Start abgelehnt; ein Fortsetzen mit einem solchen von früher bietet den Start ohne ihn an (`workspace:DIR` im Plan).
- **Eine Projektdatei, der nicht vertraut wird:** `keep` und `rules reload` zeigen sie und fragen an Ort und Stelle nach dem Vertrauen, dann geht es weiter.
- **Was Sie auf „immer“ gestellt haben, und ein Neustart:** Eine Sitzung, die mit `--no-config` (oder einem anderen `--config`, oder mit `--last-config` neu gestartet) läuft, liest die Projektdatei nicht; ihr Neustart hat nicht, was `net allow --keep` dort behielt. Sie sagt es, und `resume NAME --restart --take-kept` übernimmt es für diesen Start (`--no-take-kept` startet ohne; App und Weboberfläche fragen). `sandbox-ai keep NAME --kept-always` listet es.
- **Speicherplatz:** aufbewahrte Starts sammeln sich an; `sandbox-ai gc` räumt die alten weg ([Speicherplatz](#speicherplatz-was-sandbox-ai-aufbewahrt-und-gc)); `--no-keep` hinterlässt für Skripte nichts.
- **Die Einstellungen eines Projekts** stehen in `.sandbox-ai.json`; `sandbox-ai wizard` schreibt sie ([Projektkonfiguration und Wizard](#projektkonfiguration-und-wizard)).

## Jeder Start: Namen, lösen, aufbewahren, fortsetzen

Jeder Start eines Agenten hat einen Namen, erscheint in `sandbox-ai list` und
lässt sich über diesen Namen verwalten. Sein HOME wird aufbewahrt, sodass ein
gestoppter Start später zurückkommen kann: eine neue Sandbox mit denselben
Optionen und demselben HOME, in der der Agent sein letztes Gespräch fortsetzt.

```bash
sandbox-ai claude -w ~/src/app                    # brisk-otter-lantern: in tmux, dieses Terminal verbunden
# Ctrl-b d oder das Schließen des Terminals löst; der Agent arbeitet weiter.
sandbox-ai list                                    # was läuft oder pausiert, und die aufbewahrten Starts (auch: ps)
sandbox-ai attach brisk-otter-lantern              # wieder hinein
sandbox-ai shell brisk-otter-lantern               # eine eigene Shell darin, unter den Regeln des Agenten
sandbox-ai shell brisk-otter-lantern -- git status # ein Befehl dort; sein Exit-Status ist der des Befehls
sandbox-ai rename brisk-otter-lantern app          # ein anderer Name; die Run-ID bleibt
sandbox-ai pause app                               # jeden Prozess einfrieren
sandbox-ai resume app                              # wieder auftauen
sandbox-ai stop app                                # beenden; HOME, Optionen und Logs bleiben
sandbox-ai resume app                              # später: wiedergeboren, der Agent setzt sein Gespräch fort
sandbox-ai resume app --restart -w ~/src/lib       # beendet und neu gestartet, mit /workspaces/lib dazu (bleibt)
sandbox-ai list --history app                      # Start, Ende, Pause, Fortsetzen, Stopp, Wiedergeburt, Umbenennung
sandbox-ai list --folders                          # die Ordner jedes laufenden und aufbewahrten Starts: Workspaces, HOME
sandbox-ai delete app --yes                        # samt HOME entfernen
sandbox-ai gc --older-than 30 --dry-run            # aufbewahrte Starts, 30 Tage unbenutzt: was ginge
sandbox-ai claude --no-keep -- -p "review the diff"   # für Skripte: das HOME geht mit dem Ende
```

**Namen.** Ein Start ohne `--name` bekommt einen Codenamen aus drei Wörtern,
Adjektiv-Tier-Ding, etwa `brisk-otter-lantern` oder `calm-heron-tulip` (rund
11 Millionen, gewählt mit Pythons `secrets`; einer, der läuft, aufbewahrt ist
oder eine Historie hat, und der Name eines Teams werden übersprungen, und nach
einigen Versuchen kommt ein kurzes `-xxxx` dazu). Der Arbeitsordner bleibt in
`sandbox-ai list` sichtbar (Spalte WORKSPACE). `--name-style project` oder
`"name_style": "project"` in `~/.config/sandbox-ai/defaults.json`
(`sandbox-ai defaults set name_style project`) nennt ihn wie bisher
`AGENT-PROJEKT-xxxx` (`claude-app-3f9a`): PROJEKT ist `--project-name`, sonst
`"name"` aus der Projektdatei, sonst der Ordnername des Haupt-Workspace,
passend gemacht; `xxxx` ist zufällig. Bestehende Starts behalten ihre Namen.
`--name NAME` wählt den ganzen Namen. Team-Mitglieder behalten ihre Namen
(`TEAM-AGENT`, den Namen des Teams wählen Sie), ebenso Helfer und
MCP-Server. Namen haben 1-40 Buchstaben, Ziffern,
`_`, `.` oder `-` und beginnen mit Buchstabe oder Ziffer; `mcp-…` gehört den
MCP-Server-Sandboxen. Ein Name, unter dem ein Start läuft, pausiert oder
aufbewahrt ist, wird mit Hinweis abgelehnt (`sandbox-ai resume NAME`,
`delete` oder ein anderer Name). `sandbox-ai rename ALT NEU` ändert nur den
Namen (`sandbox-ai rename ALT` oder `--codename` gibt ihm einen frischen
Codenamen): Die Run-ID (`$SANDBOX_AI_RUN` der Sandbox, ihr Steuer-Socket,
Verbindungslogs, Freigaben und Aktivität) bleibt. Jeder Befehl nimmt den Namen
oder die Run-ID, und alles, was einen Run zeigt, zeigt seinen Namen
(`net list`, Freigaben, `activity`).

**Interaktive Starts sind Sitzungen.** Ein Start aus einem Terminal, der die
eigene Oberfläche des Agenten öffnet (kein Prompt, kein Unterbefehl), läuft
als lösbare Sitzung ([tmux-Modus](#tmux-modus)): Ein Supervisor im Hintergrund
betreibt die Sandbox, Ihr Terminal verbindet sich mit tmux darin (Fenster
`agent`, Fenster `shell`). Ctrl-b d oder das Schließen des Terminals löst die
Verbindung; der Agent arbeitet weiter, `sandbox-ai attach NAME` holt das
Terminal zurück. Endet der Agent, kehrt der Befehl mit seinem Exit-Status
zurück.

Eine Sitzung zu starten, die schon läuft, verbindet mit ihr: `sandbox-ai AGENT
--session NAME` in einem Terminal (und Start in der App) öffnet ihr Terminal,
statt zu scheitern; ein Skript bekommt weiter den Fehler, und einer pausierten
wird `sandbox-ai resume NAME` gesagt. Ein zweiter Start, während der erste noch
auf sein Terminal wartet, verbindet ebenfalls (er wartet mit). Ein Start, der
abgelehnt wird, nennt, was er sah und was hilft - `Session NAME is running with
claude, not codex; attach with: ..., stop it first: ..., or start under another
name (seen: a session of claude, in tmux, its supervisor (PID N) runs, its
terminal is there)`; einer im Vordergrund eines anderen Terminals sagt, dass es
nichts zum Verbinden gibt. Eine Sitzung, die als laufend gelistet ist, aber
keinen Agenten mehr hat (ihre tmux-Sitzung ist beendet, ihr Supervisor läuft
noch), wird von einem Start unter ihrem Namen gestoppt und neu gestartet.
`sandbox-ai session status NAME [--json]` zeigt dasselbe, ohne etwas zu
starten. Die Desktop-App sieht vor jedem Start unter einem Sitzungsnamen nach,
auf diesem Rechner oder dem Host des Starts: Mit der laufenden Sitzung
desselben Agenten wird verbunden; die eines anderen Agenten, eine pausierte
oder eine im Vordergrund wird zuerst gesagt, mit *Mit ihr verbinden* (*Sie
fortsetzen*), *Sie stoppen und starten*, *Als* einen frischen Namen *starten*
oder Abbrechen - und lehnt der Launcher einen Start trotzdem ab, stehen seine
Worte in der Zeile über dem Terminal und auf dem Board, mit denselben Knöpfen.
Das Verbinden mit einer Sitzung, die noch
startet, wartet auf ihr Terminal, solange ihr Start weitergeht (ihr Supervisor
meldet binnen 90 s einen neuen Schritt - ein Start über Tor kann Minuten
dauern). `sandbox-ai list` unterscheidet eine laufende Sitzung ohne ihr
Terminal: *running (starting)*, solange ihr Start läuft, *running (no terminal:
see its log)*, wenn sie ohne eines bleibt, und *running (no agent: its tmux
session ended; see its log)* - `--json` hat `"terminal": "starting" |
"missing" | "ended"`, `attachable`, `attach_why` und das Ende ihres
`supervisor.log` (`terminal_log`). Endet die tmux-Sitzung des Agenten, endet
auch ihre Sandbox und hält den Exit-Status des Agenten fest; `attach` sagt dann,
warum sie endete und wie es weitergeht.

#### Eine Shell in einem laufenden Start

`sandbox-ai shell NAME` öffnet eine eigene Shell im laufenden Start NAME, neben
dem Agenten und ohne sein Terminal zu nehmen; `sandbox-ai shell NAME -- BEFEHL
...` führt dort einen Befehl aus und gibt seinen Exit-Status zurück
(`-n`/`--no-tty`: kein Terminal dort, für Skripte und Pipes: Eingabe bis zu
ihrem Ende, Ausgabe und Fehlerausgabe getrennt; Standard, wenn dieses Terminal
keins hat). Die Shell steht unter **genau den Regeln des Agenten**: Ein kleines
Relay startet sie in der Sandbox, dort, wo die tmux-Fenster des Agenten laufen
(dieselbe Firejail-Einschränkung, derselbe seccomp-Filter und Benutzer-Namespace),
also mit Benutzer, `/work`, Umgebung, Firewall, Verbindungs-Proxy und CA, Mounts
und Ressourcengrenzen seines eigenen Fensters `shell`, ohne Capability, ohne
etwas vom Host und ohne Geheimnis, das der Agent nicht hat. Nichts wird per
`podman exec` in den Container gestartet (das trüge die Capabilities des
Supervisors), nichts läuft privilegiert: Nur die Bytes des Terminals und der
Exit-Status kommen heraus, wie bei `attach`. Unter macOS läuft der Client des
Relays per `podman exec` in der VM von podman machine, wie der von attach. Jede
Shell wird in der Aktivität des Starts vermerkt („shell opened by the human“,
mit BEFEHL, falls einer angegeben war, und ihr Ende mit Exit-Status), sodass
`sandbox-ai activity`, der Bericht und Monitoring sie zeigen. Das geht bei den
Starts, die `attach` erreicht (ein Start in tmux, laufend, Podman oder
Bubblewrap); eine Aufgabe im Vordergrund hat keine, ein pausierter Start wird
zuerst fortgesetzt, und ein Start einer sandbox-ai vor 0.1.97 hat sein
tmux-Fenster `shell` (`sandbox-ai attach NAME`, Ctrl-b 1), bis er neu startet
(`sandbox-ai resume NAME --restart`). Der Start eines anderen Hosts:
`sandbox-ai hosts run HOST -- shell NAME`. Die Seite Sitzungen der Desktop-App
und die Weboberfläche haben neben Verbinden einen Knopf **Shell**, der sie in
einem Terminal-Tab öffnet.

**Shells auf dem Tab der Sitzung.** In der Desktop-App steht ein kleiner
Zauberstab rechts vom Namen auf dem Terminal-Tab einer Sitzung, vor seinem [x].
Sein Menü (ein Klick darauf oder Strg+Umschalt+T; dieselben Einträge hat der
Rechtsklick auf den Tab und auf ein Terminal unter *Shells, Dateimanager und
Bereiche*) hat:

- *Shell in der Sandbox*: `sandbox-ai shell` (eine Shell *in* der Sandbox, unter
  den Regeln des Agenten);
- *Shell auf dem Host* (ihr `>_` in Rot; der ältere Name ist **Session HOST
  Shell**): eine Shell *außerhalb* der Sandbox, mit allen Ihren Rechten, auf dem
  Host, auf dem sie läuft, und in dem Ordner, in dem der Prozess der Sandbox ist;
- *Dateimanager: /work* und *Dateimanager: ~/*: der Dateimanager der App in
  /work der Sitzung (ihr erster Arbeitsbereich) und in ihrem HOME.

Ein Eintrag, der nicht geht, ist ausgegraut und sagt warum (eine Sitzung, die
nicht läuft, ein Host mit zu altem sandbox-ai). Eine Shell öffnet sich in
demselben Tab: Das Fenster des Agenten bleibt die Standardansicht, jede weitere
Shell fügt hinter dem Zauberstab ein kleines nummeriertes Symbol hinzu (das einer
Host-Shell rot), ein Klick auf ein Symbol zeigt diese Shell, ein Klick auf den
Titel des Tabs wieder den Agenten (Strg+Umschalt+S geht sie der Reihe nach
durch), und ein Rechtsklick auf ein Symbol schließt sie oder öffnet sie in einem
Fenster oder einem eigenen Tab.

**Bereiche.** Ein Terminal der Desktop-App - der Tab einer Sitzung, eine Shell in
der Sandbox, eine Host-Shell - lässt sich in Bereiche teilen, nebeneinander und
untereinander, beliebig oft: *Rechts teilen* (Strg+Umschalt+E) und *Unten teilen*
(Strg+Umschalt+U) im Menü des Zauberstabs und im Rechtsklick auf den Tab und auf ein
Terminal. Der neue Bereich ist eine Shell in der Sandbox derselben Sitzung; *Rechts
teilen mit einer Shell auf dem Host* (und *unten*) öffnet stattdessen eine Shell auf
dem Host. Jeder Bereich hat seinen eigenen Fokus (sein Rand ist in der Akzentfarbe;
anklicken, oder Strg+Umschalt+P geht zum nächsten Bereich), sein eigenes Kopieren,
Einfügen und seine eigenen Meldungen und schließt sich allein (*Bereich schließen*,
Strg+Umschalt+W, oder wenn seine Shell gut endet); das eigene Terminal der Sitzung
bleibt, bis sein Tab schließt, der letzte Bereich, der schließt, schließt den Tab, und
das Schließen des Tabs beendet jeden Bereich. Bis zu 12 Bereiche in einer Ansicht.
Bereiche werden nach einem Neustart der App nicht wiederhergestellt (der Tab der
Sitzung schon).

**Bereiche verschieben.** Die Linie zwischen zwei Bereichen leuchtet unter der Maus
auf: Ziehen ändert ihre Größe, ein Doppelklick macht sie gleich groß. Jeder Bereich
hat einen Griff (sechs Punkte: im Kopf einer Shell, sonst oben rechts im Terminal):
auf den Rand eines anderen Bereichs gezogen kommt er dorthin, auf dessen Mitte tauschen
die beiden, auf einen Bereich eines anderen Tabs geht er dorthin (der Tab unter der
Maus öffnet sich). Ein Klick auf den Griff und der Rechtsklick haben *Nach
links/rechts/oben/unten verschieben*, *Tauschen mit…*, *In einen neuen Tab
verschieben* und *In ein neues Fenster verschieben*; von dort bringt ihn *Zurück in
TAB* (oder der zurückgezogene Griff) wieder zurück. Die Shell läuft die ganze Zeit
weiter; das eigene Terminal der Sitzung bleibt in seinem Tab.

**Was die Sandbox auf Ihrem Terminal darf.** `sandbox-ai attach` und
`sandbox-ai shell` schreiben, was die Sandbox sendet, auf *Ihr* Terminal,
dessen Parser dann danach handelt. Dazwischen steht auf Ihrer Seite ein Filter
(`runtime.TerminalFilter`): Text, Farben, Cursor, Löschen, Scrollen, Modi und
Zeichensätze kommen durch, ebenso gesetzte oder zurückgesetzte Farben und die Abfragen, die ein
Terminal mit Zahlen oder seinem eigenen Namen beantwortet (Cursorposition,
Geräteattribute, Zustand eines Modus, Fenstergröße, eine Farbe: Oberflächen
warten darauf). Ein *gesetzter* Zwischenablage-Text (OSC 52) wird wie die
Abfrage danach zurückgehalten und am Ende des Befehls gesagt („the sandbox
tried to put text on your clipboard 1 time“): Was die Sandbox dorthin legt,
fügen Sie als Nächstes in eine Shell ein. `SANDBOX_AI_TERMINAL_FILTER=clipboard`
reicht ihn an ein Terminal weiter, das fragt oder dem Sie vertrauen (die
Terminal-Tabs der Desktop-App wählen es und fragen Sie). Alles andere wird ganz verworfen und erreicht das Terminal
nie: die Abfrage des Zwischenablage-Texts oder des Fenstertitels, Titel,
Hyperlinks (OSC 8), Benachrichtigungen, das Verzeichnis des nächsten Tabs (OSC
7), iTerm2s Dateiübertragung (OSC 1337), die Schrift (OSC 50), Drucker- und
Fensteroperationen, jede DCS-, APC-, PM- und SOS-Zeichenkette (Sixel,
Kitty-Grafik, tmux-Passthrough, DECRQSS, XTGETTCAP), C1-Steuerzeichen, die
Rückantwort (ENQ) und Sequenzen, die zu lang, fehlerhaft oder abgeschnitten
sind. Hat die Sandbox nach Ihrer Zwischenablage gefragt, sagt der Befehl das an
seinem Ende („the sandbox asked your terminal for the clipboard's text 2 times
(OSC 52); the request was not passed on“). `SANDBOX_AI_TERMINAL_FILTER=strict`
lässt gar keine Abfrage und keinen Zwischenablage-Text durch (eine Oberfläche,
die auf die Cursorposition wartet, kann dann hängen); `=off` gibt die Bytes
weiter, wie sie kommen, für ein Terminal, dem Sie sie anvertrauen. Ausgabe in
eine Datei oder eine Pipe wird nie verändert (`sandbox-ai shell NAME -- cat
DATEI > KOPIE`): Nur ein Terminal ist ein Parser. Ein Start im Vordergrund (eine
Aufgabe, `--no-tmux`, `sandbox-ai login`) hat Podmans Terminal, nicht diesen
Filter.

**Ein Befehl, dem das Eigene des Agenten verschlossen ist.** Der Agent und
jeder Befehl, den er ausführt, sind ein Benutzer in einer Sandbox: Die Tests
eines Projekts, ein Build-Skript oder das Installationsskript eines Pakets
können den Login des Agenten lesen (`~/.codex/auth.json`, `~/.claude`), seine
Transkripte und Einstellungen, und erreichen sein Terminal (tmux), seine Hooks
und seine MCP-Relays wie der Agent selbst. Dateirechte trennen einen Benutzer
nicht von sich selbst. In der Sandbox führt

```bash
python3 -I /sandbox/runtime.py --untrusted -- npm test
python3 -I /sandbox/runtime.py --untrusted --write /data/out --env CI -- make check
sandbox-ai shell NAME -- python3 -I /sandbox/runtime.py --untrusted -- ./configure   # vom Host aus
```

den Befehl vom Kernel eingesperrt aus (Landlock), endgültig und mit allem, was
er startet: kein Zugriff auf den Zustand der Agenten und die Zugangsdaten
unter HOME (`.codex`, `.claude`, `.config/gh`, `.ssh`, `.git-credentials`,
`.netrc`, `.npmrc`, `.aws` ...) noch auf `/sandbox` und die Ordner des
Supervisors; der Rest von HOME nur lesbar (was die Shell des Agenten bei ihrem
nächsten Start liest, kann er nicht ändern); schreibbar sind die Workspaces,
`/tmp` und was `--write PFAD` nennt; kein Weg in die Prozesse außerhalb
(`/proc/PID/environ`, Speicher, Deskriptoren; ab Linux 6.12 auch keine Signale);
wo der Kernel das Recht kennt (Landlocks Zugriffsrecht für den Pfad eines
Unix-Sockets), keine Verbindung zu tmux, den Hooks oder den MCP-Relays; und eine
Umgebung ohne die Geheimnisse des Laufs und ohne alles, was wie ein Schlüssel,
Token oder Passwort heißt (`--env NAME` behält eines). Dateien in HOME mit dem Namen eines Geheimnisses (`key.pem`, `api-key.txt`, `token_cache`, `.env`, `id_*` ...: [was gesucht wird und was nicht](security.md#die-isolation-der-sandbox)) werden beim Start des Befehls gesucht und sind nicht lesbarer als die festen Pfade. Sein Netzwerk ist das der
Sandbox. `--check` statt des Befehls sagt, was auf diesem Kernel gilt, und
`sandbox-ai doctor` („Landlock (--untrusted)“) sagt es für den Kernel des Hosts,
den jede Sandbox teilt. Ein
Kernel ohne Landlock oder einer, der den Befehl die Umgebung der Prozesse des Agenten noch lesen lässt (beim Start des Befehls beim Kernel erfragt): Der Befehl wird **nicht ausgeführt** („not run - the
command cannot be confined“), nie uneingesperrt; was ein älterer Kernel nicht
verhindern kann, steht in einer Zeile. Wie viele Dateien HOME hat, spielt
keine Rolle: Nur die Ordner auf dem Weg zu den geschützten (`/`, HOME,
`~/.config` ...) werden gelistet, nie was unter ihren anderen Einträgen liegt.
Von einem solchen Ordner werden höchstens 10000 Einträge lesbar (Punkt-Einträge
und Ordner zuerst); ein HOME mit mehr hat den Rest für den Befehl unlesbar, in
einer Zeile gesagt (`--check`: `"unreadable"`). Ein HOME, das über einen Link
erreicht wird, ist dort geschützt, wo es wirklich liegt. Das ist der Ausführer: Ob ein Agent
seine Befehle hindurchschickt, entscheidet der Agent (seine Kopie des
sandbox-ai-Skills sagt es ihm, für Code, für den er nicht bürgen kann).

**Aufgaben bleiben im Vordergrund.** `-p`, `codex exec`, `opencode run`, ein
Start ohne Terminal (Pipe, Skript), `--no-tmux`, `--probe` und `--dry-run`
laufen wie bisher im Vordergrund, mit Ausgabe und Exit-Status. Sie werden
gelistet, solange sie laufen, lassen sich per Name pausieren, fortsetzen und
stoppen und haben einen Verlauf; verbinden lassen sie sich nicht. Auch ihr HOME
bleibt (nicht bei Probes und Plänen), sodass `sandbox-ai resume NAME` das Gespräch einer solchen Aufgabe
interaktiv fortsetzen kann.

**Das HOME bleibt.** Standardmäßig bewahrt ein Start beim Ende sein HOME,
seine Optionen und Logs in `~/.local/state/sandbox-ai/sessions/ID/` auf:
`home/` (das `/root` der Sandbox: Gespräche, Einstellungen, Logins, dort
Installiertes), `session.json` (Agent, Optionen, Agent-Argumente, Name, Run),
`supervisor.log` (Ausgabe des Starters einer Sitzung), `exit.json` (Exit-Status
des letzten Laufs), `home-manifest.json` (siehe unten). `--no-keep` (oder
`"keep": false` in der Projektdatei) verwirft das HOME am Ende, wie es jeder
Start vor 0.1.30 tat: Ein frisches HOME bei jedem Start heißt, dass ein
kompromittierter Agent nichts für den nächsten Start hinterlassen kann. Das
passt zu Skripten und Einmal-Aufgaben. `--keep` macht den Standard ausdrücklich
(und übersteuert `"keep": false` der Projektdatei). `--state-dir DIR` ist ein
eigenes HOME: Es bleibt ohnehin, der Start bewahrt kein zweites auf. Probes,
Pläne und MCP-Server bewahren nichts auf. Der
[Sicherheitsmodus](security.md#sicherheitsmodi) `paranoid` bewahrt gar kein HOME auf:
Jeder Start verwirft es, `--keep` und `--session` werden abgelehnt, und ein
aufbewahrtes HOME wird darunter nicht zurückgeholt; `high` bewahrt HOMEs auf.
Ein aufbewahrtes HOME behält seine [Köder-Dateien](security.md#köderdateien-canaries) von
Lauf zu Lauf (dieselben Dateien und Tokens).

`sandbox-ai gc` entfernt Reste (Sitzungen, die ohne aufbewahrtes HOME endeten, und
die MCP-Server, die für einen beendeten Start gestartet wurden und die kein Start mehr nutzt - `--dry-run` listet sie
vorher auf, ein Server, den Sie selbst mit `mcp start` gestartet haben, ist nie darunter),
`sandbox-ai gc --older-than TAGE` zusätzlich die gestoppten aufbewahrten
Starts, die so lange unbenutzt sind, und die Verläufe verschwundener Namen;
`--dry-run` listet nur, `--json` für Programme. Mit `"keep_days": N` in
`~/.config/sandbox-ai/defaults.json` verfallen aufbewahrte Starts: Jeder neue
Start entfernt die gestoppten, die länger als N Tage unbenutzt sind (und sagt
es), und `sandbox-ai gc` nimmt N, wenn kein `--older-than` angegeben ist.
**Ohne `keep_days` verfallen aufbewahrte Starts nach 90 unbenutzten Tagen**:
`sandbox-ai gc` und sein täglicher Durchlauf entfernen die gestoppten samt HOME -
nie einen, der läuft, pausiert oder verwaist ist, nie einen, dessen letzte
Nutzung unbekannt ist -, aber erst 14 Tage nachdem das zum ersten Mal gesagt
wurde (`expiry.json` im Zustandsverzeichnis): Bis dahin listen `gc` und
`gc --dry-run` sie ("will be removed from DATE on"), `gc --usage` und die
Speicherbelegung der App nennen sie, und ein Start sagt es einmal am Tag. Um sie
zu behalten: setzen Sie sie fort, oder `sandbox-ai defaults set keep_days 0`
(verfallen nie).
`gc` entfernt auch die eigenen Pods von sandbox-ai, in denen nichts mehr läuft (von einem abgebrochenen
Starter oder einem Neustart des Rechners), dazu das, was ein solcher Start von seinem [geliehenen
VPN-Tunnel](network.md#mcp-lent-tunnel) zurückließ (seinen Ordner mit dem Token des Laufs; macOS: sein Volume) und, auf
einem Mac, das Volume seines Cairn-Relays (`sandbox-ai-cairn-RUN`, auch eines, das Podman behielt, solange ein
Container es noch nutzte; nie das eines laufenden Laufs), und nennt
die laufenden Pods, die kein Start kennt, mit dem Befehl,
der sie beendet (`sandbox-ai stop POD`). Ein Start, dessen Supervisor weg ist, während sein Pod noch läuft, ist
in `sandbox-ai list` **orphaned** (verwaist): Das Terminal einer Sitzung lässt sich noch verbinden,
`sandbox-ai stop NAME` stoppt und entfernt seinen Pod, und `sandbox-ai resume NAME` setzt ihn mit seinem HOME
und seinem letzten Gespräch fort. Eine solche Sandbox läuft nie mit offenem Netz weiter: Ihr eigener Supervisor
überwacht ihren Starter (eine Sperre im Laufverzeichnis) und kappt ihr Netz (Notschalter `all`), sobald der Starter
weg ist oder ihr Laufverzeichnis entfernt wurde; ein Starter, dessen Pod Podman am Ende nicht entfernen kann (volle
Platte), kappt es selbst, sonst beendet er den Pod, und behält das Laufverzeichnis; das Terminal, das eine Sitzung
startete, tut dasselbe, wenn ihr Supervisor endet. Jeder sagt es (Terminal, Desktop, `launcher.log`), und
`sandbox-ai list` (unter der Tabelle; `orphaned_why` in `--json`) und `sandbox-ai doctor` sagen, wann und warum der
Supervisor endete und ob das Netz gekappt ist.

Der Supervisor einer Sitzung läuft in einer eigenen Sitzung und unter Linux, wo ein systemd-Manager antwortet, in
einer eigenen systemd-Unit (`sandbox-ai-supervisor-LAUF.scope`; die von root im Systemmanager): Schließen der App,
ihres Terminalfensters oder der SSH-Verbindung, aus der er gestartet wurde, ein Neustart des Webdienstes oder
systemd-oomd, das eines davon beendet, nehmen ihn nicht mehr mit. Wo kein Manager antwortet (ein Container, macOS),
startet er wie bisher. Was ihn noch beendet, ist Ihr Benutzermanager bei Ihrer letzten Abmeldung, wenn Linger aus
ist: Ein Start über SSH oder aus der App sagt das einmal und bietet `loginctl enable-linger` an. Ein Stopp, der einen
Supervisor beenden muss, beendet auch, was in der eigenen Unit dieses Laufs übrig ist.

Der Notschalter erreicht eine verwaiste Sandbox weiterhin: `sandbox-ai net cut NAME MODUS` (und `--all-runs`, der
Notaus der App) fragt den Supervisor in der Sandbox über ihren Steuer-Socket; antwortet dort niemand, wird
stattdessen ihr Pod gestoppt, gesagt und festgehalten - ein Kappen oder Stoppen wird erst gemeldet, wenn es bestätigt
ist. Ihr Kappen aufzuheben (`off`) wird abgelehnt. `net show`, `approvals list` und `usage` funktionieren für sie,
als verwaist gekennzeichnet. Was ihren Zugang erweitern würde (`net allow`, `workspace add`, `approvals allow`,
`git-logins give`, `secrets give`, ...), wird mit Grund und Abhilfe abgelehnt, denn niemand beaufsichtigt sie:
Sichern Sie Ihre Arbeit, dann `sandbox-ai stop NAME`, dann `sandbox-ai resume NAME`.

### Wie Sitzungen erkannt werden

Ein Start hat mehrere Namen, jeder an einem Ort **des Benutzers, der ihn
gestartet hat**:

- **Seine Lauf-ID** (`claude-3f9a1c2b`, `$SANDBOX_AI_RUN` der Sandbox): eine je
  Lauf, neu bei jedem Start und jeder Fortsetzung. Der laufende Starter trägt
  sie in `$XDG_RUNTIME_DIR/sandbox-ai/runs/RUN/run.json` ein
  (`/run/user/UID/...`; ohne Laufzeitverzeichnis unter `runs/` im
  Zustandsverzeichnis): seine PID, Agent, Arbeitsbereich, Name und Podman-Pod.
  Steuer-Socket, Verbindungsprotokolle, Freigaben und Aktivität liegen unter ihr.
- **Seine Start-ID und sein Name**: Ein aufbewahrter Start (eine Sitzung oder
  eine Aufgabe, die ihr HOME behält) hat ein Verzeichnis
  `~/.local/state/sandbox-ai/sessions/ID/` mit `session.json` (Agent, Optionen,
  Name, aktueller Lauf, Pod), `exit.json` (das Ende des letzten Laufs) und
  `home/`. Die ID ist der Name, mit dem er gestartet wurde, und ändert sich nie;
  `rename` ändert nur `"name"`. Jeder Befehl nimmt den Namen, die Start-ID oder
  die Lauf-ID. Eine MCP-Server-Sandbox ist
  `~/.local/state/sandbox-ai/mcp/NAME/mcp.json` (`mcp-NAME` in der Liste).
  Das Verzeichnis einer umbenannten Sitzung behält den alten Namen. Die App zeigt es (*Sitzungsordner* im Tooltip der
  Zeile und in der Zeile unter der Liste; `sandbox-ai list --json`: `directory`), laufend oder gestoppt, auch auf einem
  Host, und bietet *Einsehen › Im Dateimanager öffnen › Sitzungsordner* (dieser Rechner) und *Pfad des Sitzungsordners
  kopieren* (auch für eine Sitzung auf einem Host: ihr Pfad dort). Eine gestoppte Sitzung listet dort auch ihre
  Arbeitsordner und ihr HOME.
- **Sein Podman-Pod**: `agent-RUN` (ein MCP-Server: `agent-mcp-NAME`), mit den
  Labels `sandbox-ai.run=RUN` und, bei einer Sitzung, `sandbox-ai.session=ID`,
  im **eigenen rootless Podman des Benutzers** (Speicher in
  `~/.local/share/containers`, Laufzeit in `/run/user/UID`).
  `podman pod ps --filter label=sandbox-ai.run` zeigt sie - als dieser Benutzer.

Alles ist also je Benutzer: `sandbox-ai list` liest Ihr Zustandsverzeichnis, Ihr
Laufzeitverzeichnis und Ihr Podman, und **`sandbox-ai list` von root sieht nur
die eigenen Starts von root**, nicht die eines Benutzers (das Podman von root
ist ein anderer Speicher). Für root gibt es eine Sicht auf alle Benutzer:

```bash
sudo sandbox-ai list --all-users             # die laufenden Starts aller Benutzer, zuerst eine Spalte USER
sudo sandbox-ai list --all-users --stopped   # auch die aufbewahrten (--mcp, -a und --json wie bei list)
sudo sandbox-ai list --user alice -a --json  # nur die von alice ("user" und "uid" in jedem Objekt)
sudo sandbox-ai stop alice:brisk-otter       # als alice auf ihren Start wirken (auch: stop --user alice NAME)
sudo sandbox-ai logs alice:brisk-otter       # blockierter Verkehr und Dateizugriffe ihres Starts
sudo sandbox-ai report --user alice brisk-otter -o /tmp/report.md
sudo sandbox-ai list --history alice:brisk-otter
```

`--all-users` und `--user` werden für jeden außer root mit Begründung abgelehnt
(Ihre eigenen: `sandbox-ai list`). Die Benutzer sind die der Benutzerdatenbank
(`/etc/passwd`, auf macOS das Verzeichnis des Systems), die ein
`~/.local/state/sandbox-ai` haben; ein eigenes `XDG_STATE_HOME` eines Benutzers
an anderer Stelle wird nicht gesehen. Die Filter sind die von `list`:
standardmäßig was läuft, pausiert oder verwaist ist, `--stopped`, `--mcp`, `-a`
(`--all`), `--json`, `--no-trunc`.

Wie root dabei sicher bleibt:

Die Desktop-App und die Weboberfläche laufen als ihr Benutzer und zeigen dessen
Starts; eine Sicht auf alle Benutzer haben sie nicht. Als root bietet die
Vervollständigung nach `stop` und `report` die Starts der anderen Benutzer als
`USER:NAME` an.

### Speicherplatz: was sandbox-ai aufbewahrt, und gc

`sandbox-ai gc --usage` (`--json` für Programme; in der App: **Speicherbelegung…** auf der Seite Sitzungen) misst,
was sandbox-ai auf diesem Rechner aufbewahrt, ohne eine Datei zu lesen und in einem Zeitbudget: jeden Start mit
seinem HOME und dessen größten Ordnern, die Logs jedes Projekts nach Art, die MCP-Server, Verläufe,
`launcher.log`, die Daten-, Cache- und Konfigurationsordner, Podman (`podman system df`, und die Images von
sandbox-ai, die ein Neubau ohne Namen zurückließ) - und was jedes `gc` freigäbe. Zuerst eine Übersicht - eine Zeile je Teil, der größte
zuerst, mit Anteil, was `gc --caches --images` davon freigäbe und wie -, dann eine Tabelle je Teil und was jeder
`gc`-Befehl freigibt, mit Summe; Größen rechtsbündig, Farbe nur im Terminal (`--no-color`, `NO_COLOR`):

```text
What sandbox-ai keeps here: 98 GiB (38 GiB in its folders, 60 GiB in Podman)  measured in 3.1 s

Summary  biggest first; RECLAIMABLE: what sandbox-ai gc --caches --images frees
  CATEGORY                SIZE  SHARE  RECLAIMABLE  HOW
  Podman images       58.9 GiB  60.0%      9.8 GiB  sandbox-ai gc --images (sandbox-ai's images a rebuild left
                                                      without a name); Podman counts 56.7 GiB reclaimable, ...
  Starts (kept HOMEs) 26.0 GiB  26.5%      7.2 GiB  sandbox-ai gc --caches; --older-than 7 frees 13.8 GiB
  Logs                 6.0 GiB   6.1%      4.2 GiB  sandbox-ai gc (compresses ended runs' logs)
  Podman volumes       1.1 GiB   1.1%            -  Podman counts 1.1 GiB reclaimable: podman volume prune ...
  Data                 1.0 GiB   1.0%            -  -
  ...
  --------------------------------------------------------------------------------------------------------
  Total               98.2 GiB   100%     21.2 GiB

Starts: 26.0 GiB in 34 start(s)  ~/.local/state/sandbox-ai/sessions
  NAME                 STATE             SIZE   CACHES  LAST USED    EXPIRES     BIGGEST IN HOME
  brisk-otter-lantern  stopped, kept   11 GiB  721 MiB  2 days ago   2027-02-12  proto-rerun 2.3 GiB, ...
  ...
What gc would free  nothing goes before you run the command
      SIZE  COMMAND                          WHAT
   9.8 GiB  sandbox-ai gc --images           8 image(s) of sandbox-ai's that a rebuild left without a name
   7.2 GiB  sandbox-ai gc --caches           the download caches (pip, uv, npm ...) in 25 stopped kept HOME(s)
   4.2 GiB  sandbox-ai gc                    about this much by compressing 5.6 GiB of logs ...
  13.8 GiB  sandbox-ai gc --older-than 7     or: 8 stopped kept start(s) unused for that long, with their HOME
  --------------------------------------------------------------------------------------------------------
  21.2 GiB  sandbox-ai gc --caches --images  Total: all of the above but the "or:" choices
```

`sandbox-ai gc --pack [--older-than TAGE] [--home NAME]` packt die HOMEs gestoppter aufbewahrter Starts (nur auf
Wunsch; aufgelistet und gefragt, oder `--yes`) in je ein Archiv daneben (`home.tar.zst`, wenn zstd installiert ist,
sonst `home.tar.xz`): geschrieben, ganz zurückgelesen und über eine Prüfsumme jedes Eintrags verglichen, bevor das
HOME entfernt wird - Links bleiben Links, nichts wird verfolgt. `resume`, `resume --review-home`,
`resume --restore-home` und ein Start dieses Namens entpacken es zuerst unter der Sperre des Starts
(`gc --unpack NAME` von Hand; `session files` und `session memory` fragen, ob sie es entpacken, und die Sitzungsdateien der App und der Weboberfläche bieten es an); ein Archiv, das nicht so zurückgelesen wird, wie es gepackt wurde, bleibt, und der
Start hält an - er startet nie mit einem leeren HOME. `gc --usage` kennzeichnet einen gepackten Start und nennt, was
`--pack --older-than 30` packen würde.

**Transkripte komprimiert statt gelöscht.** `sandbox-ai gc --compact-transcripts TAGE [--home NAME]` komprimiert die
Transkripte der Agenten, die älter als TAGE Tage sind, an Ort und Stelle - die von Claude Code (`~/.claude/projects`,
auch die seiner Subagenten), Codex (`~/.codex/sessions`, `archived_sessions`) und Pi: aus `DATEI.jsonl` wird
`DATEI.jsonl.gz` daneben (gzip Stufe 6: in jedem Python und `zcat`; echte Transkripte werden etwa 4,7-mal kleiner und
lesen sich mit etwa 300 MB/s zurück - xz spart ein Viertel mehr, liest aber dreimal langsamer, und zstd hat erst die
Standardbibliothek von Python 3.14). Nie das neueste einer Unterhaltung (das, das resume fortsetzt) und nichts anderes
dort (Claudes Auto-Memory bleibt, wie es ist); jede Datei wird daneben geschrieben, ganz zurückgelesen und nach Länge
und SHA-256 verglichen, und das Original geht nur, solange es noch dieselbe, unveränderte Datei ist. Darum ist es
auch für einen laufenden Start sicher - sein Agent hängt nur an das neueste einer Unterhaltung an, und eine Datei, in
die inzwischen geschrieben wurde, bleibt, wie sie war. `sandbox-ai session files` (Sitzungsdateien… in App und Web),
der Export und resume lesen ein komprimiertes wie zuvor; resume legt das neueste wieder hin, wo nur noch ein
komprimiertes übrig ist; `gunzip DATEI.jsonl.gz` holt eines von Hand zurück. Die Unterhaltungen von OpenCode sind eine
SQLite-Datenbank: nicht komprimiert. Erst gezeigt und gefragt (oder `--yes`).

**Die Speicher-Prüfung.** `sandbox-ai gc --check [--json]` misst, was sandbox-ai aufbewahrt, und listet, was frei
werden könnte - jeweils wie viel, den genauen Befehl und ob es sicher ist, während Starts laufen (Caches leeren,
Build-Ausgabe oder Toolchains entfernen, die Transkripte komprimieren, einen gestoppten aufbewahrten Start packen, der
30 Tage nicht genutzt wurde, was ein einfaches gc frei macht, die namenlosen Images von sandbox-ai, Log-Ordner, in die
ein halbes Jahr nichts geschrieben wurde) - und wie jeder Start seit der letzten Prüfung gewachsen ist (eine kleine
Historie im Zustandsordner; `sandbox-ai list --json` nennt die Größe jedes Starts dabei als `"storage"`). Über
`storage_threshold_gb` (5) sagt sie "12,4 GiB könnten frei werden …"; ein Start, der seit der Prüfung davor um mehr
als `storage_growth_gb` (2) gewachsen ist, wird genannt. `--dry-run` wendet nichts an und hält nichts fest; `--home
NAME` ist der Speicher dieses einen Starts: sein HOME nach Art, Logs und Checkpoints seines Projekts, sein Wachstum und
jede Aktion dafür (auch seine Transkripte älter als 90 Tage entfernen, entpacken, die Log-Dateien seines Projekts
entfernen, in die 14 Tage nichts geschrieben wurde: `gc --only --logs-older-than TAGE --home NAME`). Jeder Befehl des
Plans ist ein `gc --only ...` (das und nichts sonst: keine Reste, kein Ablauf, keine Log-Kompression) oder `gc --pack
--home NAME`; im Terminal fragt die Prüfung danach, was frei werden soll (die Nummern, `a` für alles), und führt es aus. Die App führt die Prüfung bei ihrem Start und dann wöchentlich selbst aus (`storage_check`: off, weekly,
daily) und zeigt über der Schwelle einen Hinweis, der **Optimieren…** öffnet (Sitzungen, und je Host auf
der Seite Hosts): den Plan mit einem Häkchen je Eintrag und einem **Ausgewählte anwenden**, vorher gefragt.
**Speicher…** (ein Symbol in der Zeile einer Sitzung und ihr Kontextmenü) ist die Ansicht `--home NAME` eines Starts,
auch eines anderen Hosts.

**Was kostbar ist, was neu entsteht** (`sandbox-ai gc --report [--json]`). Ein aufbewahrtes HOME wächst durch das,
was die Werkzeuge holen, nicht durch das, was zählt: In einem echten waren Download-Caches (uv, pip, npm, Cargos
Registry, Gos Modul-Cache ...), Modelle, Toolchains und `node_modules` der größte Teil von 7,5 GiB,
die Unterhaltungen und das Gedächtnis wenige MiB. `gc --report` misst, wo der Platz liegt, je Projekt und je Start,
und sagt jeweils, was es ist: *wertvoll* (Unterhaltungen, Gedächtnis, Einstellungen, Anmeldungen, Shell-Dateien - von
keinem Aufräumen je entfernt), *die Arbeit des Agenten* und was die Werkzeuge neu erzeugen - *Caches*, *Modelle*,
*Toolchains*, *Build-Ausgabe* - sowie die Archive gepackter HOMEs; darunter, was jeder `gc`-Befehl freigäbe. Die eine
Einteilung dahinter ist `sandbox/state_classes.py` (ein Pfad ist nur dann neu erzeugbar, wenn er dort genannt ist, nie
innerhalb von etwas Kostbarem, gleich wie er heißt); gc, das Packen und das Kopieren eines Starts nutzen sie.

- `gc --caches` leert die Download-Caches der gestoppten aufbewahrten Starts (die Liste ist `state_classes.CACHES`;
  auch, was Go schreibgeschützt anlegt), `gc --caches --models` auch die geladenen Modelle (Hugging Face, PyTorch Hub:
  groß, langsam neu zu holen - vorher aufgelistet und gefragt, oder `--yes`). Ein Start, der läuft, oder dessen HOME
  Ihr eigener Ordner ist (`--state-dir`), bleibt unberührt.
- **Standardmäßig aufräumen** (`prune_caches`, true; `sandbox-ai defaults set prune_caches false` behält sie): Die
  Caches, die ein Start angelegt hat, entfallen beim Ende des Starts (die Werkzeuge holen sie bei seiner Fortsetzung
  neu), ein einfaches `gc` leert sie in den HOMEs der gestoppten Starts, der tägliche Durchgang in denen, die eine
  Woche ungenutzt sind, und `gc --pack` lässt sie aus dem Archiv weg. Ein mit `sandbox-ai stop` beendeter Start (auch
  der Stopp der App) behält sie bis zum nächsten einfachen `gc` oder dem täglichen Durchgang: Der Stopp hält die Sperre
  des Starts, und das Ende eines Starts räumt nur ein HOME auf, das es sperren kann. Eine Anmeldung, die ein Werkzeug in
  einem solchen Ordner ablegt (das Token von Hugging Face), bleibt beim Leeren des Ordners erhalten. Warum Caches
  vorher blieben: Nur neun Ordner waren benannt, nur auf Wunsch (`gc --caches` oder gesetztes `storage_caches_days`),
  das Packen nahm sie mit, und Gos schreibgeschützter Modul-Cache ging nie.
- `gc --keep-per-project N [--min-age TAGE]` entfernt von den aufbewahrten Starts jedes Projekts (nach Workspace) die
  über die neuesten N hinaus, die gestoppt und seit `--min-age` Tagen (14) ungenutzt sind: mit Datum, Rang und Größe
  aufgelistet und vorher gefragt (oder `--yes`; `--dry-run` listet nur) - samt HOME, also auch ihre Unterhaltungen.
  Nie ein Start, der läuft, pausiert oder verwaist ist, einer auf Ihrem eigenen Ordner oder einer ohne Projekt. Die
  Speicherprüfung bietet es als Eintrag an (die neuesten 3, nie von selbst angehakt); **Optimieren…** der App zeigt
  `gc --report` unter dem Plan, je Projekt.

`sandbox-ai gc --logs-older-than TAGE` entfernt die Log-Ordner, in die so lange nichts geschrieben wurde - Projekte,
die es nicht mehr gibt oder die nicht genutzt werden -, samt ihren Berichten; nie einen, in den ein registrierter
Lauf schreibt (unmittelbar vor dem Entfernen jedes Ordners noch einmal geprüft). `--dry-run` nennt jeden mit seinem
Projekt, wo ein Start oder ein Verlauf es kennt, und ob dieser Ordner noch existiert; `gc --usage` sagt, was 30, 90
und 180 Tage freigäben. `gc` entfernt auch die MCP-Wurzeldateisysteme (`~/.local/share/sandbox-ai/mcp-rootfs/SHA256`),
die keine Server-Definition, kein Team und kein Server-Zustand nennt und die älter als eine Woche sind - jedes wird
aus seinem geprüften Archiv neu entpackt, wenn ein Server es braucht. `supervisor.log` und `mcp-calls.jsonl` eines
MCP-Servers rotieren bei 32 MiB, solange er läuft (`NAME.ZEIT.gz` daneben, 256 MiB davon je Log); `gc` und sein
täglicher Durchlauf tun dasselbe für einen Server, der nicht läuft, und entfernen seine entschiedenen Freigaben, die
älter als 30 Tage sind. `audit.jsonl` der Weboberfläche rotiert bei 16 MiB.

**Logs bleiben 30 Tage.** `sandbox-ai gc` und sein täglicher Durchlauf entfernen jede Log-Datei, in die länger als
`log_days` Tage (Standard 30) nichts geschrieben wurde: die älteren Teile, die Logs beendeter Läufe, die gemeinsamen
Logs eines Projekts, das kein Lauf nutzt - der letzte Schreibzugriff einer Datei ist ihr neuester Eintrag. Nie das Log,
das ein laufender Lauf schreibt (seine älteren Teile schon), und nur im Zustandsverzeichnis (ein `--log-dir` anderswo
gehört Ihnen). Ohne `log_days` in Ihren Defaults beginnt das 14 Tage, nachdem es Ihnen zuerst gesagt wurde - von `gc`,
`gc --usage`, der Aufräum-Übersicht der App oder einem Start (einmal am Tag, solange die 14 Tage laufen); der tägliche
Durchlauf im Hintergrund vermerkt nur, dass er solche Logs fand (`state/log-days.json`). `sandbox-ai defaults set
log_days 90` behält sie länger, `log_days 0` bis zu ihren Größengrenzen. Ein aufbewahrter Start behält sein HOME
länger (`keep_days`, 90) als seine Logs: `activity` und `report` eines nach 30 Tagen fortgesetzten Starts beginnen
dann. Die Logs enthalten, was der Agent gesendet und empfangen hat (Bodies, Unterhaltungen, Befehle): eine kürzere Zeit
ist auch eine Frage des Datenschutzes. `gc --usage` sagt, was Komprimieren freigäbe, an einer Stichprobe jeder Art von
Log gemessen. Wie viel weniger die Logs seit 0.1.98 brauchen (Lesezugriffe summiert, wiederholte Bodies und Downloads
als Verweis, LLM-Anfragen als Deltas): [Review 1](../../../docs/reviews/state-logs-review-1.md),
[Review 2](../../../docs/reviews/state-logs-review-2.md), [Review 3](../../../docs/reviews/state-logs-review-3.md) (mit den Zahlen
hinter „keine Datenbank“).

**Wiedergeburt.** `sandbox-ai resume NAME` taut einen pausierten Start auf; bei
einem gestoppten, aufbewahrten Start entsteht eine neue Sandbox mit denselben
Optionen und demselben HOME (eine *Wiedergeburt* mit neuer Run-ID, im Verlauf
mit dem Namen verknüpft), und der Agent setzt sein letztes Gespräch fort:
`claude --continue`, `codex resume --last`, `opencode --continue` (jeweils auf
`/work` beschränkt, bei jedem Start dasselbe), und `--continue` bei OpenCode 2,
Hermes, Qwen Code, Pi, oh-my-pi, Mistral Vibe und ZCode, `goose session --resume`; Letta Code macht von selbst
weiter, DSH, OpenHands und nanobot listen ihre eigenen Sitzungen zur Auswahl. Die ursprünglichen
Agent-Optionen (von der Befehlszeile, sonst `agent_args` der Projektdatei, etwa
`--model sonnet`) bleiben bis zum ersten Prompt davor erhalten; Prompts,
Einmal-Aufgaben (`-p`, `exec`, `run`) und Gesprächswahlen (`--resume`) werden
nicht wiederholt. Mit `--binary` werden die ursprünglichen Argumente wieder
verwendet. Die `.sandbox-ai.json` des Projekts wird bei jedem Start neu
gelesen. `--session NAME` (die ältere Form) startet eine aufbewahrte, benannte
Sitzung oder holt eine gestoppte dieses Namens zurück; dabei angegebene
Optionen gelten nicht (der Starter warnt und nennt sie). Mit `--state-dir VERZ`
(angegeben oder aus der Projektdatei) behält die Sitzung diesen Ordner als ihr
HOME, bei jeder Fortsetzung, statt eines eigenen; `--probe` startet keine
Sitzung, und die Ablehnung nennt die Option und woher sie kam (die Optionen des
Starts, die Projektdatei, ein Preset). **Laufende Prozesse
werden nicht gesichert:** Es überleben `home/` und die Workspaces. Prozesse,
`/tmp`, der tmux-Verlauf und anderswo im Container geschriebene Dateien sind
weg; einen Dev-Server oder Build, den der Agent gestartet hatte, muss man neu
starten. „Letztes Gespräch" ist das jüngste in diesem HOME; eines, das von Hand
im Fenster `shell` begonnen wurde, hat also Vorrang.

**Die Optionen einer Wiedergeburt.** `sandbox-ai resume NAME` mit
Starter-Optionen nach dem Namen ändert die gespeicherten Optionen des Starts für
diese und alle späteren Wiedergeburten: `sandbox-ai resume web --gui --cpus 4
--allow-host docs.example.org`. Eine Option mit einem Wert (`--cpus`,
`--memory`, `--gui`, `--mode`, `--canaries` / `--no-canaries` ...) ersetzt die
gespeicherte; eine Listen-Option (`--allow-host`, `--env`, `--rules`,
`--allow-pypi` ...) fügt ihren Wert hinzu (einmal). `--drop-option OPTION`
nimmt alle Werte von OPTION heraus (eine Einzel-Option fällt auf ihren Standard
zurück), `--drop-option allow-host=example.org` einen Wert; auch ein früher
hinzugefügter Mount oder MCP-Server lässt sich so entfernen. Host-Pfade werden
von dort aus absolut gemacht, wo Sie den Befehl aufrufen. Bevor etwas
gespeichert wird, durchläuft der Start die Prüfungen eines neuen Starts (der
`--dry-run` des Starters mit den geänderten Optionen: die Richtlinie des
Administrators, der Sicherheitsmodus, private Orte, die Projektdatei und ihr
Vertrauen, Geräte); abgelehnt ändert sich nichts, und ein laufender Start
(`--restart`) wird geprüft, bevor er gestoppt wird. Nicht durch eine
Wiedergeburt änderbar: sein Name, sein HOME (`--keep`, `--state-dir`), Backend
und Podman-Dienst, `--config` und seine Workspaces (`--workspace` fügt einen
hinzu, wie `--mount` und `--mcp` die ihren). Was die Projektdatei setzt, gehört
nicht zu den gespeicherten Optionen: Dafür die Datei ändern. Ein Start, dessen
gespeicherte `--mcp`-Server auf diesem Rechner nicht mehr definiert sind (aus
`~/.config/sandbox-ai/mcp.json` entfernt, oder eigene Server eines Projekts bei
gespeichertem `--no-config`), wird abgelehnt, bevor etwas startet, mit ihren
Namen und dem Weg ohne sie: `sandbox-ai resume NAME --drop-option mcp=SERVER`. Im Terminal fügt das Fortsetzen
sie aus den Katalogen hinzu (gefragt) oder setzt, Nein zuerst, ohne sie fort; die Frage der App und der Weboberfläche vor dem Fortsetzen bietet dasselbe an (`session options NAME --drop-option mcp=SERVER`).
Jeder Start lehnt einen MCP-Server, den kein Katalog definiert, vorab ab (auch
sein Probelauf), und eine neue Sitzung, deren erster Start scheitert, wird nicht
aufbewahrt: Derselbe Start läuft nach der Behebung einfach erneut.

**Was sich im HOME geändert hat.** Ein aufbewahrtes HOME ist das Einzige, womit
ein kompromittierter Agent seinen nächsten Start erreichen könnte: eine Zeile
in `.bashrc`, ein Hook in `.claude/settings.json`, ein Plugin oder Skill, ein
MCP-Server in `~/.claude.json`, ein Git-Alias, eine SSH-Konfiguration, eine
`.pth`-Datei, die Python ausführt. Darum hält der Starter bei jedem Start eines
aufbewahrten HOME ein Manifest dieser Dateien fest (Hashes, Rechte, Linkziele
und den Text kleiner Dateien ohne Schlüssel oder Tokens), im Verzeichnis des
Starts außerhalb des HOME, wo die Sandbox es nicht erreicht. Bei der
Wiedergeburt wird das HOME damit verglichen, und jede Änderung seit dem letzten
Start wird genannt, bevor die Sandbox startet; im Terminal bestätigen Sie mit
Enter (oder brechen mit `n` ab). `sandbox-ai resume NAME --review-home` zeigt
stattdessen die Unterschiede (`--json` für die App: `changes` mit `path`,
`change`: added, removed, changed, mode oder type, und `diff`). Das Manifest geht mit `session export`, `copy`/`move` mit Zustand und `duplicate` mit: der erste Resume am anderen Ende nennt, was sich seit dem letzten Start hier geändert hat. Änderungen, die
Sie selbst gemacht haben oder die der Agent auf Ihren Wunsch gemacht hat (eine
Einstellung, ein Plugin), sind zu erwarten; alles andere ist ein Grund,
nachzusehen, bevor es weitergeht. Schlüssel und Tokens (`~/.ssh/id_*`,
`.git-credentials`, `.netrc`, ...) werden nur per Hash verglichen und nie
gezeigt. Was der erste Start eines Agenten selbst schreibt, wird nicht
genannt: ein leerer Ordner, OpenCodes `~/.config/opencode/.gitignore`, Hermes'
Standard-`SOUL.md` und die Telemetrie-Antwort von sandbox-ai in seiner
`config.yaml`, Qwen Codes erste `settings.json` und
`extensions/extension-enablement.json`, die Vorlagen in nanobots Workspace
(`SOUL.md`, `USER.md`, `AGENTS.md`, `HEARTBEAT.md`, `cron/jobs.json`), Pis
erste `settings.json`, Mistral Vibes erste `trusted_folders.toml`,
das Notiz-Mod von sandbox-ai in Letta Code; Letta Codes Bericht über das Laden
seiner Mods (`mods/diagnostics/latest.json`) wird nie genannt, seine
`settings.json` ohne den zuletzt genutzten Agenten, die gewählten Modelle und
die IDs der Agenten verglichen; nanobots
`config.json` wird mit dem verglichen, was die Einstellungen von sandbox-ai
beim Start daraus machen; eine spätere Änderung daran schon.

**Pausieren und stoppen.** `sandbox-ai pause NAME` friert den ganzen Podman-Pod ein
(cgroup-Freezer) oder schickt mit Bubblewrap SIGSTOP an jeden Prozess des
Sandbox-Baums (bei einer Aufgabe im Vordergrund: unterhalb ihres Starters, der
Ihr Terminal behält); `sandbox-ai resume NAME` taut ihn auf; `sandbox-ai list` zeigt ihn solange als pausiert. `stop` schickt SIGTERM an den
Supervisor (oder den Starter der Aufgabe), der normal aufräumt, einschließlich
des Rückschreibens der Claude-Anmeldedaten; MCP-Server-Sandboxen (`mcp-NAME` in
der Liste) werden ebenso gestoppt. Befehle, die einen Start ändern, halten eine
Sperre; ein zweiter gleichzeitiger scheitert mit einer Meldung, statt doppelt
zu starten. Nach einem Absturz, `kill -9` oder Neustart konnte der Supervisor
seinen Podman-Pod nicht entfernen; die nächste Wiedergeburt entfernt ihn, aber
nur, wenn der Pod das Label dieses Starts trägt (`sandbox-ai.session`); jeden
anderen Pod dieses Namens lässt sie in Ruhe, und die Meldung nennt den Befehl
`podman pod rm --force`.

**Verlauf.** Jeder Name hat einen kleinen Verlauf in
`~/.local/state/sandbox-ai/history/NAME.jsonl` (Start, Ende mit Status, Pause,
Fortsetzen, Stopp, Wiedergeburt, Umbenennung, Löschen; jeweils Zeit und
Run-ID), gezeigt von `sandbox-ai list --history NAME` (`--json` für Programme).
Beim Umbenennen wandern die Einträge des Starts zum neuen Namen.

**Die Liste.** `sandbox-ai list` (oder `sandbox-ai ps`) zeigt, was läuft oder
pausiert, jeden Start mit aufbewahrtem HOME (auch gestoppte) und die laufenden
MCP-Server-Sandboxen; `--all` (`-a`) zeigt zusätzlich die MCP-Server, die nicht
laufen. Unter jedem Start steht, was zu ihm gehört, eingerückt mit `├─`/`└─`:
die MCP-Server und Helfer, mit denen er gestartet wurde oder die er erreicht,
und der Lauf eines Helfers unter seinem Lead. Ein Server, den mehrere Starts
nutzen, steht einmal, unter dem Start, für den er gestartet wurde (sonst unter
dem ersten, der ihn nutzt), und nennt die anderen (`also serves NAME`); die
MCP-Server, die kein gelisteter Start nutzt, folgen nach den Starts. `--flat`
(`-f`) listet jede Zeile für sich. Laufende Starts stehen zuerst, der neueste
zuerst; STARTED sagt wie `docker ps`, wie lange es her ist; Ihr HOME steht als
`~`, und ein Workspace, der zu lang für das Terminal ist, wird in der Mitte
gekürzt, Anfang und letzter Ordner bleiben (`~/.local/…/work`, unten in einem
Terminal mit 140 Spalten; ganz mit `--no-trunc` oder `--wide`). MODE ist der
Sicherheitsmodus (`pentest` im Pentest Mode, `ask allow` dahinter bei
`--ask allow`, beides rot); VERSION die sandbox-ai-Version, die ihn gestartet
hat - eine ältere als die installierte ist gelb, und eine Zeile unter der
Tabelle sagt, wie man sie neu startet (ein laufender Start behält Proxy und
Runtime der Version, die ihn gestartet hat). `--json` bleibt
wie es ist: jedes Feld, ganze Pfade und UTC-Zeiten, in der Reihenfolge der
Registry.

```
NAME                           KIND     AGENT     STATE    MODE    VERSION  STARTED       HOME  WORKSPACE
opencode-tor-network-a3fb      session  opencode  running  medium  0.2.91   2 hours ago   kept  ~/c0de/tor-network
├─ mcp-search                  mcp      -         running  -       -        2 hours ago   -     ~/.local/state/…/work
└─ mcp-fetch                   mcp      -         running  -       -        2 hours ago   -     ~/.local/…/work  (also serves claude-sandbox-ai-public-20c7)
claude-sandbox-ai-public-20c7  session  claude    running  high    0.2.90   21 hours ago  kept  ~/c0de/sandbox-ai-public
peers-ng-session               session  claude    stopped  -       0.2.88   2 weeks ago   kept  ~/c0de/peers-ng
└─ mcp-yara                    mcp      -         stopped  -       -        12 days ago   -     -
mcp-demo                       mcp      -         running  -       -        an hour ago   -     ~/.local/state/…/work
claude-sandbox-ai-public-20c7 runs on an older sandbox-ai (0.2.90; installed: 0.2.91): sandbox-ai resume claude-sandbox-ai-public-20c7 --restart
```

Im Terminal ist die Tabelle farbig: die Überschriften fett, NAME und KIND nach
Art (Sitzung cyan, Lauf blau, MCP-Server magenta, Helfer violett), STATE nach
Zustand (läuft grün, pausiert gelb, verwaist und beschädigt rot, gestoppt grau).
`--no-color` (`-nc`, oder `--color=never`) schaltet die Farbe ab,
`--color=always` behält sie auch in einer Pipe; eine Pipe, `NO_COLOR`
([no-color.org](https://no-color.org)) und `TERM=dumb` bedeuten keine Farbe,
und `--json` ist nie farbig. Ein Server vermerkt in seiner `mcp.json` den
Start, für den er gestartet wurde (`started_for`, seit 0.1.78; ältere Server
werden nach den Starts eingeordnet, die sie nutzen). Die Mitglieder eines
Teams (`sandbox-ai team`) stehen unter ihrer Leitung. `list --json` nennt für
jede Zeile `listed_under` (den Start, unter dem sie steht, oder `null`), für
ein Teammitglied `lead` (den Namen der Leitung), für einen MCP-Server `serves`
(der Start, für den er gestartet wurde, zuerst), `started_for` (dessen Name
oder `null`) und `owner_recorded` (ob seine `mcp.json` sagt, für wen er
gestartet wurde: `false` bei einem Server einer Version vor 0.1.78).

**Die älteren Formen** bleiben: `--session NAME` und `sandbox-ai session
list|attach|pause|resume|stop|delete` wirken wie bisher, auf dieselben Starts
(der Einzelbefehl `sandbox-session` ist entfernt).

Beim Verbinden läuft nie ein tmux-Client auf dem Host: Der tmux-Server gehört
dem Agenten und könnte einem verbundenen Client Befehle auftragen.
Stattdessen startet ein Relay in der Sandbox, hinter Firejail, `tmux attach`
auf einem eigenen Pseudo-Terminal, und `sandbox-ai attach` tauscht mit ihm über
`tmux/relay/attach.sock` nur Terminal-Bytes und die Fenstergröße aus.
`sandbox-ai shell` arbeitet genauso über `tmux/relay/shell.sock`: Ein zweites
Relay dort startet die Shell (oder den Befehl), und nur ihre Bytes und der
Exit-Status kommen heraus. Die beiden Sockets bindet der Supervisor, bevor die
Sandbox startet, in einem Ordner, der in ihr nur lesbar ist, und übergibt sie
den Relays als offene Deskriptoren: Kein Programm der Sandbox kann unter ihren
Namen einen eigenen Socket ablegen und Ihre Tasten oder Ihren Befehl
entgegennehmen (den Ordner `tmux/` der Sitzung selbst darf die Sandbox
beschreiben, und bis 0.1.116 lagen die Sockets dort). Ein beendetes Relay
hinterlässt einen Socket, an dem niemand antwortet: attach und shell schlagen
fehl, sie erreichen nie einen anderen Prozess. Eine vor 0.1.117 gestartete
Sitzung, die noch läuft, behält ihre Sockets, wo sie waren. Jedes Relay bedient
eine begrenzte Zahl von Verbindungen zugleich (16 verbundene Terminals, 32
Shells). `--session` lässt sich nicht mit `--state-dir` oder `--probe`
kombinieren.

### Zu einer laufenden Sandbox hinzufügen

Was eine Startoption gibt, lässt sich meist auch geben, während die Sandbox
läuft - nur durch den Menschen (die Befehle erreichen den Supervisor des Laufs
über seinen Steuer-Socket, den nichts in der Sandbox erreicht). Was eine
Zusicherung des Starts schwächen oder anders ausfallen würde als ein Start,
wird nicht im Lauf angeboten: Sein Befehl sagt das in einem Satz und nennt den
Neustart, der es gibt, **Mit neu starten**: `sandbox-ai resume NAME --restart
OPTION...` (erst wie ein neuer Start geprüft, ein Start, der scheitern würde,
lässt sie laufen; HOME und Unterhaltung bleiben). Die App stellt dafür eine
Frage, wo immer sie einer laufenden Sitzung eine Komponente verweigert: "NAME
braucht für X einen Neustart: jetzt mit X neu starten? Sein Zustand bleibt
erhalten; der Agent macht weiter." Die ganze Bestandsaufnahme mit beiden
Bewertungen:
[docs/design/runtime-components.md](../../../docs/design/runtime-components.md).

Was die Sandbox eines laufenden Starts jetzt hat, Teil für Teil, und das Urteil
jeder Option: `sandbox-ai session parts NAME [--json]`, `sandbox-ai session parts --all --json` (alle laufenden Starts in einem Prozess: `{"starts": [...]}`, so fragt die App einen Host) - jeder Teil als die
Startoption, die er ist (`--toolchain go`), von seinem Start (`start`, beim Start
in run.json festgehalten: seine Befehlszeile mit der seiner Projektdatei; ein Wert
von `--env` und `--mcp-env` wird nie festgehalten) oder im Lauf gegeben
(`added`); was wieder herausgenommen wurde, steht nicht darin. Das **Board** der
App zeigt es an seinen Teilen, solange das Projekt läuft: jeder Wert ist **jetzt
in der Sandbox** (●), **nur in den Optionen** (○, mit **Jetzt hinzufügen**: der
eigene Aufruf und die Frage der Seite Sitzungen für diese Art), oder **wartet auf
einen Neustart** (◌, mit dem Grund); ein Knopf, **NAME damit neu starten…**,
stellt die eine Neustart-Frage und nennt jeden Wert, der darauf wartet. Was die
Sandbox im Lauf bekam und kein Teil hält, steht am Agent-Teil (und am Teil seiner
Art) mit **Jetzt entfernen**. Nichts davon ändert das Board (was Anwenden
schreibt).

| Startoption | Im Lauf | Urteil |
|---|---|---|
| `--browser` (`--browser-control`, `--browser-profile`) | `sandbox-ai browser start NAME [ART] [--control C] [--profile P] [--keep]`, `browser stop NAME` | im Lauf; der Agent wurde ohne ihn gestartet (mit Agenten-Steuerung nennt ihn sein Intro) |
| `--mcp`, `--helper` | `mcp attach NAME START --live`, `mcp attach --helper AGENT START --live` | im Lauf; manche Harnesses lesen ihre Server nur beim Start |
| `--with AGENT` | `agents add START AGENT` | im Lauf, wo das Image den Agenten hat; sonst `--restart` |
| `--kit`, ein Plugin | `kits attach`, `plugins attach` | im Lauf; was nur beim Start lädt, wird gesagt |
| `--toolchain` | `toolchain attach` | im Lauf; eine ältere Shell liest `/opt/toolchains/env.sh` |
| `--workspace`, `--mount` | `workspace add DIR\|DATEI [--ro] [--name N]` | im Lauf, unter `/workspaces/NAME` |
| `--allow-*`, `--dns`, `--nameserver`, `--allow-host-port` | `net allow` | im Lauf |
| `--offline` | `net cut NAME all` | im Lauf (es nimmt nur weg) |
| `--api-key`, `--git-token-*` | `secrets give`, `git-logins give` | im Lauf |
| `--device`, `--gpu dri` | `devices add` | im Lauf |
| `--memory`, `--cpus`, `--pids` | `limits` | im Lauf |
| `--mode`, `--rules`, `--budget`, `--name` | `mode`, `rules reload`, `spend raise`, `rename` | im Lauf |
| `--service` | `sandbox-ai service add NAME SPEC [--keep]`, `service remove NAME SERVICE` | im Lauf; `$SANDBOX_AI_SERVICES` ist die des Starts (sein Intro nennt ihn) |
| `--mcp-limits`, `--mcp-mount` eines angehängten Servers | `mcp change NAME START [--limits ...] [--mount ...] [--keep]` | im Lauf: nur die Instanz dieses Starts startet neu (ein offener Aufruf endet mit einem Fehler, der es sagt) |
| `--cairn`, `--artex`, `--tmp-size` | `sandbox-ai resume NAME --restart --artex` (`--cairn`, `--tmp-size GRÖSSE`) | Neustart: Cairns Worker bekommen ihre Einrichtung beim Start; ARTEX' Konsolen-Weiterleitung gehört dem Starter; die Größe von `/tmp` ist nicht in jedem Mount-Namensraum sicher (die Bestandsaufnahme sagt warum) |
| `--secret-env` | `sandbox-ai secrets give NAME GEHEIMNIS --env [--as VARIABLE] [--keep]`, `secrets revoke NAME VARIABLE` | im Lauf, Grenze: neue Shells bekommen sie (`bash -c`, Login-Shells); die eigene Umgebung des laufenden Agenten kann sich nicht ändern |
| `--vpn`, `--vpn-bypass-*`, `--profile egress-all`, `--no-inspect`, `--no-proxy`, `--nested-containers`, `--gui-wayland` | keiner | Neustart: im Lauf hinzugefügt schwächte es, was ein Start zusichert (Verbindungen vor einem Tunnel liefen außerhalb) |
| `--gui`, `--audio`, `--gpu nvidia\|rocm`, `--identity`, `--llm`, `--env`, `--image`, `--backend`, `--subnet`, `--network` | keiner | Neustart: festgelegt, wenn Sandbox oder Agent starten (seine Umgebung, sein Image, sein Netz) |

## tmux-Modus

tmux ist der Standard, und damit ist jeder interaktive Start lösbar: Sind
stdin und stdout ein Terminal, läuft der Start als
[Sitzung](#jeder-start-namen-lösen-aufbewahren-fortsetzen). Ein Supervisor im
Hintergrund betreibt die Sandbox, der Agent läuft darin in tmux mit den
Fenstern `agent` und `shell` (beide hinter derselben Firejail und Firewall),
und Ihr Terminal verbindet sich. **Ctrl-b d oder das Schließen des Terminals
löst die Verbindung**; der Agent arbeitet weiter, `sandbox-ai attach NAME` holt
ihn zurück. Endet der Agent, bleibt die Shell; mit dem letzten Fenster endet die
Sandbox, und der Befehl kehrt mit dem Exit-Status des Agenten zurück. Der Name
des Starts (ein Codename oder `--name`) wird beim Start ausgegeben und
von `sandbox-ai list` gezeigt.

tmux wird nur genutzt, wenn die Agent-Argumente reine Optionen sind (`claude`,
`claude --model opus`); ein Unterbefehl, Prompt oder eine
Ausgabe-und-Ende-Option (`claude -p`, `claude mcp list`, `codex exec`,
`opencode run`, `--version`) läuft im Vordergrund ohne tmux, damit Ausgabe und
Exit-Status sichtbar bleiben. Aus bleibt es auch bei Probes, MCP-Servern,
`--binary` und mit `--backend bwrap`, wenn der Host kein tmux hat. Solche Starts
werden verfolgt (gelistet, solange sie laufen, per Name pausiert und gestoppt,
mit Verlauf), lassen sich aber nicht verbinden. `--no-tmux` lässt den Agenten
ebenfalls im Vordergrund laufen; `--tmux` besteht auf tmux (und scheitert ohne
Terminal).

## Projektkonfiguration und Wizard

```bash
./sandbox-ai wizard                  # interaktive Einrichtung, schreibt .sandbox-ai.json
./sandbox-ai wizard edit [VERZ]      # vorhandene Konfiguration eines Projekts ändern
./sandbox-ai wizard trust DATEI      # Konfiguration prüfen und vertrauen
./sandbox-ai wizard forget DATEI     # aus der Vertrauensliste entfernen
```

Was eine laufende Sandbox bekam (erlaubte Hosts, Ordner, MCP-Server ...), kann
bei ihrem Ende in diese Datei: [Speichern, was ein Lauf bekam](network.md#speichern-was-ein-lauf-bekam-wenn-er-endet).

Der Wizard fragt Projektverzeichnis, den [Sicherheitsmodus](security.md#sicherheitsmodi)
(Enter behält den geerbten: dann wird nichts geschrieben; spätere Fragen bieten
nur an, was der Modus erlaubt), weitere Workspaces, Agent, Backend, Netz
(oder einen mit `sandbox-ai llm` angelegten LLM-Server, für jeden Agenten; für
OpenCode auch direkt einen lokalen Server), Modus ohne Rückfragen, GUI, tmux und
Logs ab. Das Netz ist `default` (nur der Anbieter des Agenten), `development`
(dazu PyPI, GitHub und die APIs von OpenAI und Anthropic), `frontier`, `dns`,
`egress-all` oder `offline`; außer bei offline setzt danach eine erweiterte
Frage (Standard nein) die eigenen Adressen der Sandbox (`--subnet`, mit Podman
`--subnet6`), beim Eintippen gegen die Routen dieses Hosts geprüft. Antworten
lassen sich wie in einer Shell
bearbeiten (Backspace, Pfeiltasten, Ctrl-A/E/U, Verlauf mit Pfeil hoch), Tab
ergänzt Pfade. Danach folgen drei optionale Blöcke, jeweils hinter einer
Ja/Nein-Frage:

- **Weitere Netzziele**: Host-Sets (`--allow-github`, ...), `--allow-host`,
  `--allow-tcp`, `--allow-net` und mit Podman `--allow-host-port` (ein Dienst auf
  diesem Host, etwa ein lokales Gitea).
- **Git**: `--git-identity` und Push-Tokens für github.com und eigene Server
  (etwa ein lokales Gitea). Den Token eingeben (verdeckt; er wird als
  Geheimnis `GIT_TOKEN_HOST` in `sandbox-ai secrets` aufbewahrt) oder eine Host-Variable
  nennen (Vorgabe `SANDBOX_GH_TOKEN`, bzw. `GH_TOKEN`/`GITHUB_TOKEN`, falls
  gesetzt). Einen Token für das `origin`-Remote des Projekts, gelesen
  als Text aus `.git/config`, ohne git auszuführen, bietet er nur nach
  ausdrücklichem Ja an (Vorgabe Nein): Der Agent kann diese Datei ändern.
  Gespeichert werden nur Variablennamen, nie Tokens; noch nicht gesetzte
  Variablen meldet der Wizard.
- **Weitere Optionen**: `--workspace-ro`, `--state-dir` (ein eigenes HOME in
  einem festen Ordner, das alle Starts des Projekts teilen; jeder Start behält
  ohnehin ein eigenes HOME), `--mount`, `--env`, `--mcp`, `--gui-screen`,
  `--gui-vnc`, ein freies Feld für jede andere Starter-Option, geprüft vom
  Parser des Starters, und die Projekt-Schlüssel `"name"` (der PROJEKT-Teil der
  automatischen Startnamen) und `"keep"` (nein: das HOME jedes Starts wird an
  seinem Ende verworfen).

**Bearbeiten.** `sandbox-ai wizard edit [VERZ|DATEI]` (oder `new` in einem Projekt
mit Konfiguration, Antwort `edit`) lädt die vorhandene `.sandbox-ai.json` und
zeigt ihre Teile als Menü: Agent, Backend, Workspaces, Netz, Verhalten
(Rückfragen, Display, tmux, Logs), weitere Netzziele, Git, weitere Optionen,
Agent-Argumente, Startnamen und HOME (`"name"`, `"keep"`) und für
Fortgeschrittene alle Launcher-Optionen als eine Zeile.
Jeder Teil stellt seine Fragen erneut, mit den aktuellen Werten als Vorgabe:
Enter behält einen Wert, `-` leert eine Liste, und im Terminal steht eine
Optionszeile fertig zum Bearbeiten da. Vorhandene Push-Tokens lassen sich
einzeln behalten; Optionen, nach denen der Wizard nicht fragt, bleiben in der
freien Optionszeile; Beschreibung, Agent-Argumente, MCP-Definitionen, `"name"`
und `"keep"` bleiben erhalten. Vor dem Schreiben zeigt der Wizard die neue Datei und was sich ändert
(`- alte Option`, `+ neue Option`). Eine nicht vertraute Datei (neu oder seitdem
geändert: Der Agent kann sie schreiben) wird zuerst vollständig gezeigt und nur
nach ausdrücklichem Ja verwendet; beim Schreiben wird genau das geprüfte Ergebnis
vertraut.

Jede Eingabe wird sofort geprüft, die fertige Konfiguration zusätzlich mit
den Prüfungen des Starters; würde er den Start verweigern (etwa weil eine
Token-Variable noch nicht exportiert ist), sagt der Wizard vor dem Schreiben
warum. Danach zeigt er das Ergebnis und schreibt `.sandbox-ai.json` ins
Projekt. Für ein
lokales LLM landet die OpenCode-Konfiguration unter
`~/.config/sandbox-ai/opencode/`, außerhalb des Workspace: Der Starter lehnt
Quellen für `--local-config`, `--copy`, `--auth-file` und `--mount` ab, die
der Agent durch einen Symlink ersetzen könnte.

Ein Starter liest `.sandbox-ai.json` danach automatisch aus dem
Haupt-Workspace; `--config DATEI` wählt eine andere Datei, `--no-config`
ignoriert sie. **Der Ordner, in dem Sie starten,
entscheidet:** Liegt dort eine `.sandbox-ai.json`, ist er das Projekt – der Haupt-Workspace (`/work`)
und die Datei, die gilt –, und was `--workspace` nennt, folgt als weitere Workspaces (`/workspaces/NAME`);
ohne Projektdatei dort ist wie bisher der erste `--workspace` der Haupt-Workspace. Ein `--workspace`, der
diesen Ordner noch einmal nennt (`.`, `$PWD/`), zählt einmal; einer darin oder darüber (`--workspace
packages/web` aus der Wurzel eines Monorepos) ist der Ordner, den Sie gewählt haben, und Ihre Reihenfolge gilt.
Jeder Start nennt, welcher Ordner `/work` ist und welche Konfiguration gilt. (Starts, die sandbox-ai selbst
baut – aus der App, der Weboberfläche, `team start`, `resume` und `restart` –, nehmen ihre Workspaces, wie sie
sind: Eine Projektdatei, die später in ihrem Startordner auftaucht, übernimmt sie nie.) Optionen mit Wert auf der Kommandozeile haben Vorrang vor denen
der Datei, eine Auth-Wahl (`--copy-auth`, `--no-auth`, `--auth-file`,
`--import-codex-auth`, ein `--copy` einer Anmeldedatei) ersetzt die der Datei, und Agent-Argumente nach `--`
ersetzen die gespeicherten; einen Schalter, den die Datei setzt (z. B.
`--offline`), kann die Kommandozeile nicht aufheben, dafür `--no-config`
verwenden. **Eine Projektdatei wirkt
erst, wenn Sie ihr vertrauen:** Ein geklontes Repository könnte die Sandbox
sonst erweitern (`--egress-all-allow`, `--mount ~/.ssh:…`). Der SHA-256 jeder
vertrauten Datei liegt in `~/.config/sandbox-ai/trusted.json`; der Wizard
vertraut, was er schreibt, und jede Änderung verlangt erneut
`sandbox-ai wizard trust`, das genau die angezeigten Bytes vertraut. `wizard trust DATEI --show [--json]` zeigt nur die Datei und ihren SHA-256, `--digest SHA256`
vertraut ihr danach ohne Rückfrage, wenn sie noch genau diesen Inhalt hat (so machen es App und Web,
nachdem sie sie gezeigt haben), und `wizard trust --list [--json]` listet die vertrauten Dateien. Die Datei
wird aus einem einzigen Lesevorgang gehasht und ausgewertet, muss eine reguläre
Datei sein und wird als Symlink abgelehnt. Das Löschen einer vertrauten Datei
hebt ihre Einschränkungen nicht still auf: Der Starter bricht mit einem Fehler
ab, bis sie wiederhergestellt ist, `--no-config` angegeben wird oder
`sandbox-ai wizard forget DATEI` sie aus der Vertrauensliste entfernt.

**Eine laufende Sandbox behält die Projektdatei, die ihr Start gelesen hat.**
Ihr Agent kann `/work/.sandbox-ai.json` schreiben. Deshalb behält der Start die
Bytes und den Hash der Datei dort, wo keine Sandbox hinkommt (im Ordner seines
Laufs und seines aufbewahrten Starts), und alles, was auf die laufende Sandbox
wirkt, nimmt diese Kopie, nie die Datei, wie sie jetzt ist: `agents add`,
Helfer, `team from-session`, `mcp attach --live`, `browser start`, `service
add`, `kits attach`, `mcp change`, die Seite einer Brücke, ein für sie neu
gestarteter MCP-Server und der Plan von `sandbox-ai mode`. Eine Datei, die
seitdem erschien, sich änderte oder entfernt wurde (und der Sie so nicht
vertraut haben), ändert für den Lauf nichts: Der Befehl sagt es in seiner
Antwort ("… changed while it runs (by its agent?)"), und es wird einmal als
Schutzmaßnahme des Laufs festgehalten. Ein Lauf eines älteren sandbox-ai hat
keine Kopie: Er bekommt die Datei nur, solange sie genau die vertraute ist (eine nie
vertraute: keine, wie sein Start keine hatte), sonst wird die Ergänzung mit den
Auswegen abgelehnt. Ein neuer Start eines aufbewahrten
Starts (`resume`, `--restart`) liest die Datei, wie sie jetzt ist, die
Vertrauensprüfung gilt also; seine Ablehnung nennt `sandbox-ai wizard trust
DATEI` und `sandbox-ai resume NAME --last-config`, das ihn einmal mit der Datei
startet, wie sein letzter Start sie gelesen hat (solange diese Datei noch in
Ihrer Vertrauensliste steht). Die Datei
darf weder `--workspace` (der Haupt-Workspace ist der Ort der Datei) noch
`--session`, `--config` oder interne Optionen setzen, und Optionsnamen müssen
ausgeschrieben sein (keine Abkürzungen). Pfade (`workspaces`, `--mount`,
`--state-dir`, Token-Dateien ...) müssen absolut sein oder mit `~` beginnen,
damit die Datei überall dasselbe bedeutet, egal wo der Starter aufgerufen wird.
Der Schlüssel `"rules"` enthält ein [Regelwerk](approvals.md#regelwerke), das mit der Datei
gehasht wird; es kann nur einschränken, was Ihre eigenen Regelwerke erlauben.
`--rules` lässt sich in einer Projektdatei nicht setzen: Eine Regeldatei an
anderer Stelle wäre vom Hash nicht erfasst. `"log_debug": true` wirkt wie
`--log-debug`. `"mode": "high"` wählt den [Sicherheitsmodus](security.md#sicherheitsmodi)
des Projekts (`--mode` auf der Kommandozeile hat Vorrang). `"name": "shop"` ist der PROJEKT-Teil der automatischen Namen
von `--name-style project` (`claude-shop-1a2b`; Vorgabe: der Ordnername des Haupt-Workspace; `--project-name`
auf der Befehlszeile hat Vorrang); `--name` und `--project-name` sind in
`options` nicht erlaubt. `"keep": false` verwirft das HOME der Starts des
Projekts am Ende (`--no-keep`; `--keep` auf der Befehlszeile hat Vorrang).
`"budget": 5` ist, was ein Start des Projekts für seine Modellanfragen höchstens
in USD ausgeben darf (`--budget`, das Vorrang hat;
[Kostengrenzen](approvals.md#kostengrenzen-sandbox-ai-spend---budget)).

```json
{
  "version": 1,
  "agent": "opencode",
  "options": ["--local-config", "/home/ich/.config/sandbox-ai/opencode/app-1a2b3c4d5e6f.json",
              "--allow-tcp", "192.168.1.20:11434", "--no-tmux"],
  "workspaces": ["/home/ich/src/shared-lib"],
  "agent_args": []
}
```
