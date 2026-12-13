# sandbox-ai-app auf Deutsch (ausführlich)

Teil der [Kurzfassung auf Deutsch](../README_DE.md). Der gesamte deutsche Text der App-Beschreibung, wie er bisher im README stand.

sandbox-ai-app ist eine grafische Oberfläche für sandbox-ai (Python, Qt/PySide6). Sie setzt jede
Option des Launchers, startet Agenten und Sitzungen - in einem Terminal-Tab der App oder einem
Terminalfenster -, beantwortet, was laufende Sandboxen fragen (*Freigaben*: Verbindungen,
Namensauflösungen, Pushes trotz Datenschutz-Warnungen, zu öffnende URLs, mit Countdown bis zur
Ablehnung nach 60 s, Desktop-Benachrichtigung und Zähler in der Navigation), zeigt Statistiken aus den
Logs (Modellaufrufe und Tokens, Hosts, gesendete Zugangsdaten nur mit Namen, Pushes, Ablehnungen,
Programme, MCP-Werkzeugaufrufe), kopiert Dateien aus den Arbeitsordnern und HOMEs von Sandboxen und
Sitzungen heraus und hinein (symbolische Links werden angezeigt, aber nie verfolgt), zeigt die
Agent-Images und Ihre Varianten mit ihren Paketen und bearbeitet ihre Erweiterungen (Paketlisten, Dateien und
ein Containerfile-Fragment mit Syntaxhervorhebung, Zeilennummern, den Befunden der Prüfung direkt im Text
und einer Vorschau des fertigen Containerfiles; gespeichert über `sandbox-ai images extend`, gebaut im
Terminal), zeigt live, was die Agenten in einem Lauf, einer Sitzung oder einem
Projekt getan haben (*Aktivität*: Eingaben, Antworten, Werkzeugaufrufe, Befehle, Dateiänderungen, Netzwerk,
Freigaben, MCP-Aufrufe, Tokens; mit Filtern, Details, Export als JSON oder Text und Sprung zu Verbindungen
und Dateien), verwaltet Anmeldungen und Geheimnisse (Werte werden nie angezeigt und
nur über die Standardeingabe übergeben) und meldet neuere sandbox-ai-Versionen.

Jede Aktion läuft über die Kommandozeile von sandbox-ai; die App kann nichts, was die Kommandozeile
nicht kann. Farbschema (System, hell, dunkel) und Sprache (System, Englisch, Deutsch) werden auf der
Seite *System* eingestellt. Für die Terminal-Tabs braucht es QtWebEngine (`PySide6-WebEngine`) und
xterm.js, das `scripts/vendor_xterm.py` geprüft (sha512) von registry.npmjs.org holt; ohne beides
öffnen sich Befehle in einem Terminalfenster.

Fertig gebaut, mit sandbox-ai, Python und PySide6 darin: das AppImage für Linux und `sandbox-ai.app` für macOS auf
der [Release-Seite von sandbox-ai](https://github.com/c0decave/sandbox-ai/releases) (ohne QtWebEngine; die Befehle
dazu im README von sandbox-ai, „Vier Wege zur Installation"). `sandbox-ai-app --self-test` baut das Hauptfenster
gegen das gefundene sandbox-ai, lädt dessen Launcher und beendet sich mit 0 (oder 1 und dem Problem, ohne Dialog;
mit `QT_QPA_PLATFORM=offscreen` auch ohne Bildschirm).
`sandbox-ai-app --version` nennt Version und Ordner der App und das sandbox-ai, das sie lädt.

Eine App pro Benutzer: Ein zweiter Start zeigt das Fenster der laufenden App. Nach einem Update ist das die ältere -
ein Start bittet sie, sich wie mit ihrem eigenen Beenden zu beenden (mit ihren Fragen; nicht übernommene Änderungen am
Board bleiben erhalten), und läuft als neue Version weiter; bleibt sie oder ist sie älter als 0.1.99 (sie kann nicht
gebeten werden), sagt der Start, welche Version läuft, von wo und wie sie zu beenden ist (auf stderr und in einem
Meldungsfenster). Ein Start für den Infobereich (`--hidden`) übernimmt nie.

Die Tabs über den Seiten sind die Projekte (eine Projektauswahl oben links gibt es nicht mehr: sie kostete Platz,
den die Seiten brauchen); die Kopfzeile ganz oben zeigt das aktuelle mit dem Zustand seiner `.sandbox-ai.json` und
seinem Ordner, rechts davon die Schaltflächen (Browser, der Film - nur wenn sich das Video zur Seite abspielen oder
herunterladen lässt -, Notaus, Fensterknöpfe). *+* neben den Tabs listet die Projekte, die sandbox-ai und die App
kennen (zuletzt geöffnete, vertraute Projektkonfigurationen, Sitzungen, laufende Sandboxen, dauerhaft gemerkte
Freigaben, frühere Läufe), dazu *Ordner öffnen…* und *Neues Projekt (Assistent)…*. *Hilfe → Touren → Geführte Tour* führt durch jede Seite in der Reihenfolge der Navigation (was
sie kann, was man dort probiert; Zurück, Weiter, Esc beendet) und wird beim ersten Start einmal angeboten. Jede Seite hat außerdem eine eigene Tour (F1 auf der Seite, *Hilfe → Bereichs-Touren*, das Kontextmenü der Navigation oder *Diesen Bereich kennenlernen* in der geführten Tour): wenige Schritte, jeder umrahmt das Bedienelement, um das es geht. Die Abschnitte der Navigation klappen per Klick ein, *Ansicht → Navigation* klappt alle ein oder aus, *Nur Symbole* (Strg+Umschalt+B) macht sie zu einer schmalen Symbolleiste. Die App schreibt bei jeder Art von Start `~/.local/state/sandbox-ai/app.log` (rotiert, bei einem Absturz mit dem Python-Stack aller Threads); der *Debug-Modus* (*Einstellungen → Fenster*, `--debug`) protokolliert jeden Schritt, *Hilfe → Log anzeigen* zeigt das Ende des Logs, *Hilfe → Intro noch einmal ansehen* spielt das Intro. Es gibt vier Intros, die dasselbe auf eigene Weise erzählen - KI-Agent, Sandbox, Schutz - und auf derselben Titelkarte enden: *Klassisch* (die Marke öffnet sich zur Sandbox, Anfragen gehen durch den Proxy), *Glaswürfel* (ein Netz aus Licht wächst in einem Glaswürfel, die Wände halten, ein einziger Port lässt Erlaubtes hinaus), *Nachtstadt* (Lichtspuren zu den erlaubten Hosts einer Skyline, eine Freigabe, ein Köder-Schlüssel löst den Kanarienvogel aus: Leck verweigert, Lauf angehalten) und *Tresor* (eine Blaupause: Seccomp, NoNewPrivs, Firejail-Namespaces, Podman oder Bubblewrap, Firewall und Proxy schließen sich wie Tresorringe um den Agenten, jede Schicht hält etwas auf, der Proxy fügt den Schlüssel draußen ein). *Einstellungen → Darstellung → Intro-Animation*: *Bei jedem Start eine andere* (Standard; sie wechseln sich ab, nie zweimal dieselbe hintereinander) oder immer die gewählte; *Intro noch einmal ansehen* spielt die nächste. Jede Seite, jeder Bereich und jedes Teil des Boards hat ein kleines rundes *?*: Es erklärt, was das Ding ist, wozu es dient, was passiert, wenn man es benutzt, und welche Option der Befehlszeile dahintersteht; *Mehr in der Hilfe* öffnet die Seite *Hilfe* (Navigation, Abschnitt *System*; *Hilfe → Hilfe*, Umschalt+F1) beim passenden Abschnitt. Die Hilfe erklärt jede Seite und Funktion der App und die Konzepte von sandbox-ai, durchsuchbar auf Englisch und Deutsch; *Hilfe → Touren durch eine Aufgabe* führen über mehrere Seiten durch ganze Aufgaben (erster Start, eigenes Board als eigene Vorlage, Freigaben und Netzwerk, Vorlagen-Galerie, die Hilfe selbst) und haken erledigte Schritte ab. Auf dem Board zieht man Bausteine per Drag and Drop dorthin, wo sie hin sollen (eine gestrichelte Karte zeigt die Stelle), verbindet Teile durch Ziehen vom rechten Anschluss auf ein anderes Teil (Esc bricht ab) und legt Ordner und Dateien aus dem Dateimanager als Arbeitsordner oder Einbindung ab; eine `.sandbox-ai.json` öffnet ihr Projekt, eine Vorlagen-Datei wird importiert. Doppelklick und Enter fügen Bausteine weiterhin hinzu; jede Änderung ist ein Schritt von Rückgängig. Ein Teil,
den man aus der Liste des Boards hinzufügt, wird Frage für Frage eingerichtet, mit dem, was das Board danach noch
findet; *Schritt für Schritt einrichten…* im Inspektor fragt für einen vorhandenen Teil erneut. *Einstellungen →
Darstellung* schaltet beides ab. *Start* ist eine Seite mit zwei Ansichten desselben Starts und einem Schalter darüber
(*Board* | *Experte*, F6): das Board (die Vorgabe) zeigt ihn als Bausteine, Experte als Felder und als ganze
Befehlszeile, die sich bearbeiten lässt; was in der einen geändert wird, steht sofort in der anderen, Rückgängig gilt
für beide, und Start führt aus beiden denselben Befehl aus. Eine Zeile, die sich nicht lesen lässt, ändert nichts und
sagt darunter, warum; Optionen, die kein Baustein zeigt, stehen auf dem Baustein *Weitere Optionen*. Start,
Verbindungen, Statistik, Dateien, Freigaben, Sandboxen und Kits folgen dem
Projekt. Offene Projekte, Sitzungen und Sandboxen stehen als Tabs über den Seiten (Zustand als Punkt, Kontextmenü
zum Anhängen, Pausieren, Fortsetzen, Stoppen; schließen mit Mittelklick oder Strg+W, verschieben per Ziehen,
wechseln mit Strg+Tab; *+* öffnet weitere); jedes Projekt behält sein eigenes Board samt Rückgängig und Zoom, eine
neu startende Sitzung oder Sandbox bekommt automatisch einen Tab, der Tab einer normal beendeten geht nach einem
Moment von selbst (eine gescheiterte bleibt markiert), und die Tabs laufender Starts bleiben über einen Neustart
erhalten. Jede Liste hat ein Rechtsklick-Menü mit den Befehlen ihrer Seite für die gewählten Zeilen. Eine Menüleiste (Datei, Ansicht, Einstellungen - *Einstellungen…*, Strg+, -, Gehe zu, Hilfe) und Schaltflächen im Kopf (Minimieren, Maximieren,
Vollbild, Systembereich, Beenden) ersetzen fehlende Fensterknöpfe; die Bausteine und Eigenschaften des Boards und
die offenen Freigaben sind abdockbare Bereiche, deren Anordnung gespeichert wird. Alles, was im Fenster
eingerichtet ist - Größe und Zustand, Seite, eingeklappte Abschnitte, Bereiche, Trenner, Sortierung und
Spaltenbreiten, Filter, Ordner der Dateidialoge, Tabs, das Formular der Seite Board je Agent und je Projekt Zoom
und nicht übernommene Änderungen des Boards (mit Hinweis, Rückgängig und Verwerfen) -, steht nach einem Neustart
wieder da (`~/.config/sandbox-ai/app/state.json`, 0600, atomar geschrieben); Geheimnisse gelangen nie in die
Datei, und eine beschädigte Datei wird beiseitegelegt und gemeldet. Die Navigation ist in
Abschnitte gegliedert (Projekt: Board, Sitzungen, Terminals, Freigaben; Verwalten mit dem Dateimanager zuerst, Monitoring, System); Strg+1 … Strg+9
öffnen die ersten neun Seiten. Unten rechts im Fenster steht die Version der App, daneben die von sandbox-ai, wo sie sich unterscheiden. *Sitzungen* zeigt jede Instanz von sandbox-ai im Konto - einmalige Läufe (auch aus einem
Terminal oder einer anderen App gestartet), Sitzungen, MCP-Server und noch nicht angemeldete Launcher - mit den
passenden Aktionen; *Stoppen…* nutzt `sandbox-ai session stop`, `mcp stop` oder `net stop`, *Alle beenden…*
`sandbox-ai stop --all`, und *Browser* zeigt den eigenen Browser einer Sandbox als Tab neben dem Terminal ihrer
Sitzung. *Terminals* listet
über den Tabs jeden Start, der auf diesem Rechner (oder einem Host) läuft, gleich wie er gestartet wurde: Ein
Klick verbindet einen Start in tmux (ein Tab je Start); ein Start im Vordergrund (`--no-tmux`, eine Aufgabe,
kein Terminal) sagt, warum es nichts zum Verbinden gibt. *Kits & Plugins*
zeigt alle Kits (auch das eingebaute `egm` mit dem Elephant-Goldfish-Plugin) und auf dem Reiter *Marktplätze* jeden
Marktplatz des Hosts (den von sandbox-ai, die der Kits, des Plugin-Speichers, von Claude und Codex) mit seinen
Plugins und ihrem Zustand (`sandbox-ai plugins marketplaces`),
legt Kits, Skills, Plugins, Marktplätze und Hooks über `sandbox-ai kits` an und trägt ein Kit über *Übernehmen* des
Boards (gezeigt, geschrieben, vertraut) in das Projekt ein. Die Hooks eines Kits stehen mit ihrer Freigabe da;
*Hooks prüfen und freigeben…* startet `sandbox-ai kits trust-hooks KIT` in einem Terminal, wo Sie jede Datei lesen
und bestätigen (die App gibt nie selbst frei). *LLM-Server* verwaltet die Server von `sandbox-ai llm` (Hinzufügen,
Bearbeiten, Prüfen, Modelle, Entfernen; *Verbindung testen* vor dem Speichern) und zeigt, was jeder geladen hat und
wie viel Speicher er belegt (`sandbox-ai llm status`), und in einem Block *Limits*, was das Konto oder der Schlüssel jedes Servers
noch hat (aus den Antworten gelesen; eine erlaubte aktive Abfrage mit Ergebnis und Alter; Einstellungen › *Nutzungslimits*). *Teams* startet und beendet Teams von Agenten
(`sandbox-ai team`), mit Mitgliedern und Aufgabenbrett. *Zugangsdaten* zeigt eine Übersicht und je Art einen Reiter:
Agenten-Logins, Geheimnisse, Git- und Veröffentlichungs-Logins, Identitäten und VPN-Profile. *Hosts* verwaltet
andere Rechner über SSH: Version, Updates (auch *Von hier aktualisieren…*), Doctor, Vorgaben und Weboberfläche je
Host. Fast jede Seite arbeitet auf diesem Rechner oder, über die Host-Auswahl, auf einem Host.

Der *Dateimanager* zeigt links den Ordner einer Sandbox (Arbeitsordner und HOME jeder laufenden Sandbox und Sitzung,
das Projekt, einen gewählten Ordner oder über *SSH…* ein entferntes System: Ihr eigenes OpenSSH mit seinem
SFTP-Subsystem, nur Schlüssel und ssh-agent, ein unbekannter Host-Schlüssel erst nach einem Ja, ein geänderter
abgelehnt), rechts diesen Rechner: Kopieren (F5), Verschieben (F6), neue Ordner und Dateien, Löschen, Umbenennen,
Rechte, Eigenschaften mit Ordnergröße, Ziehen und Ablegen (zwischen und in den Bereichen, was immer sie zeigen - zwei entfernte Systeme über diesen Rechner -, auf das Pfadfeld, auf die Auswahl eines Bereichs - ein Menü fragt, welcher Ort oder zuletzt besuchte Ordner -, auf den Editor zum Öffnen einer Datei, aus anderen Programmen auch auf ein entferntes System; wo nicht abgelegt werden kann, sagt die Statuszeile warum, Esc beendet ein Ziehen; die Dateien eines entfernten Systems gehen erst nach dem Kopieren hierher an andere Programme), *Zuletzt* und freier Platz je Bereich. Jeder Bereich kann
woanders auflisten - *Dieser Rechner*, die Hosts von sandbox-ai mit Namen (*Host lab*, beim Wählen über SSH verbunden,
ab dem HOME des Hosts) oder ein über *SSH…* verbundenes System -, so gehen Projektdaten von diesem Rechner auf einen
Host, zurück oder von Host zu Host (zwischen zwei entfernten Systemen über diesen Rechner); Kopieren auf einen Host
von sandbox-ai fragt zuerst und nennt, was dorthin geht. Dateien öffnen
sich im Editor der App (Text mit Suchen und Ersetzen, Strg+F und Strg+H, oder Hex), Markdown gerendert (mit Front Matter,
Hinweisen und Formeln wie auf GitHub; nichts läuft, nichts kommt aus dem Netz, Links werden nie gefolgt - ein Web-Link
erst nach einer Rückfrage, die die Adresse zeigt, wie sie gesendet wird). *Erweiterte Einstellungen…* auf *LLM-Server* setzt die
Sampling-Parameter und den Schleifenschutz (`sandbox-ai llm set`), *Modelle auf dem Server…* lädt, entlädt und hält
Modelle (`sandbox-ai llm loaded|load|unload`); *Eigenschaften…* auf *MCP-Server* ändert Grenzen, Netz, Ordner,
Variablen und VPN eines Servers (`sandbox-ai mcp set`). Terminal-Tabs lassen sich verschieben, Alt+1 … Alt+0 zeigen
die ersten zehn (unter macOS Control), Strg+Umschalt+C/V kopieren und fügen ein, und nach einem Neustart der App
kommen die Tabs laufender Starts wieder; ein Link im Terminal eines Laufs hinter Tor wird nur zum Kopieren angeboten.
*Datei → Browser* (Strg+Umschalt+O) öffnet einen Chromium-Browser zum Anmelden bei Cloud-Abos, *Datei →
Notaus* (Strg+Umschalt+X) kappt das Netz jeder Sandbox hier und auf Ihren Hosts. *Hilfe → Videos zu den Seiten*
spielt neunzehn kurze, deutsch gesprochene Videos mit Untertiteln (Umschalt+F2: das zur gezeigten Seite; einmal aus
dem Release dieser Version geladen, oder aus dem neuesten veröffentlichten, solange es das eigene noch nicht gibt). Jeder
Dialog und jedes zusätzliche Fenster hat oben rechts ein [x] und schließt mit Esc. Das Protokollfenster unten auf
jeder Seite zeigt, was die App tat und warum (was ein Start gefragt wurde, worauf er wartet, warum er abgelehnt
wurde, jeder `sandbox-ai`-Befehl mit Exit-Status), ab einer Stufe und aus einem Bereich; *Für einen Fehlerbericht
kopieren* legt Versionen, System und die letzten 400 Zeilen von `app.log` und `launcher.log` in die Zwischenablage,
Geheimnisse maskiert.

**Das Board, was es kann (Liste vom 2026-11-24).** *Neues Projekt…* ist der erste Knopf der Board-Zeile (auch
Datei > Neues Projekt… und das Menü der Fläche): der Assistent auf diesem Rechner; gibt es einen Host von `sandbox-ai
hosts`, fragt es zuerst, wo - dieser Rechner oder ein Ordner dieses Hosts, aus seinen Ordnern gewählt oder eingetippt,
nach Rückfrage dort angelegt, wenn es ihn noch nicht gibt (ein Ordner, über SFTP; auf diesem Rechner wird nichts
angelegt), und als Projekt dieses Hosts geöffnet (der Host neben Übernehmen gewählt); ein Host, dessen sandbox-ai noch
keine Projektdateien lesen kann (`wizard trust --show`), wird mit dem nötigen Update abgelehnt. Das Teil *Toolchains* bietet die Toolchains des Hosts
in einer Auswahlliste an - die seines Lagers und des signierten Katalogs, jede Version (`jdk`, `jdk@17`) -, in der
Ersteinrichtung wie in den Eigenschaften, und seine Zeile *Registrys* sagt für jede, was sie vom Netzwerk braucht und
was der Start tut: von selbst geöffnet, geschlossen gehalten (*Paket-Registrys geschlossen halten*,
`--toolchain-offline`) oder vom Sicherheitsmodus high oder paranoid abgelehnt (aus dem Probelauf des Launchers). Das
Teil *Agent* hat das Kästchen *Dem Agenten sagen, was seine Sandbox hat* (an; abgewählt: `--no-intro`; der Standard
für jeden Start: Einstellungen > Neue Projekte, `agent_intro`). Die Eigenschaften eines Teils öffnen groß genug für
ihre Zeilen: angedockt wird die Leiste so breit, wie sie es brauchen (höchstens 60 % des Fensters, für ein Teil, das
weniger braucht, zurück auf Ihre eigene Breite); als Fenster werden sie auf ihren Inhalt bemessen und beim Öffnen über
dem Hauptfenster zentriert. Wer von einer Sitzung auf *Terminals* oder *Sitzungen* zum Board wechselt,
sieht dort deren Tab und Projekt. Das Teil *Netzwerk* listet, nur lesbar, was die anderen Teile öffnen (*Von anderen
Teilen geöffnet*): die Registrys einer Toolchain, den Server einer Git-Anmeldung, den Host eines API-Schlüssels, den
Modellserver, eine Agenten-Funktion - jedes mit seiner Quelle, so wie es die Prüfung des Boards durch den Launcher
sagt (`reach` in seinem Probelauf; dieselbe Liste zeigen `sandbox-ai net show` und Freigaben › Jetzt erlaubt für einen
laufenden Start); was die Toolchains brauchen und der Start geschlossen hält, steht mit dem Grund dabei („abgelehnt
durch mode high“), und die Registrys der Toolchains lassen sich von dort schließen und wieder öffnen (der Schalter des
Teils Toolchains). *Auf dem Board zeigen* (ein Knopf der Sitzungs-Zeile und der erste Eintrag des Rechtsklick-Menüs
dort, außerdem im Rechtsklick-Menü eines Terminal-Tabs und des Terminals selbst) zeigt das Board mit dem Projekt der
gewählten Sitzung - ihr Tab geöffnet oder gewählt, ihr Board (eines ohne Eigenes: aus den Optionen gebaut, mit denen
die Sitzung gestartet wurde), das Teil Agent ausgewählt; bei einer Sitzung eines anderen Hosts wird dieser Host auf
dem Board gewählt und ihr Ordner dort geöffnet.

*Einsehen › Protokolle* im Rechtsklick-Menü eines Starts in *Sitzungen* (und *Protokolle* im Rechtsklick-Menü eines
Terminal-Tabs) öffnet die eigenen Protokolle des Starts in einem Protokollbetrachter der App: das Supervisor-Protokoll
(`supervisor.log` einer Sitzung oder eines MCP-Servers), das Launcher-Protokoll (`launcher.log` seines Hosts), das
Verbindungslog (die Seite Verbindungen), die MCP-Aufrufe (einer je Zeile), abgewiesene Verbindungen und Dateizugriffe
(`sandbox-ai logs NAME`) und den Verlauf der Freigaben (solange er läuft); was der Start nicht hat, ist ausgegraut, mit
dem Grund. Gelesen wird über `sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls --json` auf seinem Host (über
SSH; ein zu altes sandbox-ai dort sagt, dass es ein Update braucht), im Hintergrund: die neuesten Zeilen der letzten
8 MiB, Geheimnisse maskiert, Steuer- und Bidi-Zeichen maskiert dargestellt. *Folgen* holt alle paar Sekunden, was neu
geschrieben wurde; dazu Zeilenumbruch, Suchen (Strg+F, F3 / Umschalt+F3), Kopieren, *Kopie speichern…*, *Im
Dateimanager öffnen* (nur auf diesem Rechner) und *Neu laden*; ein Fenster je Start und Protokoll.
*Einsehen › Im Dateimanager öffnen* (und *Dateimanager* im Rechtsklick-Menü eines Terminal-Tabs) listet die Ordner des
Starts - jeden Arbeitsordner, sein HOME, seinen Laufordner (dort liegt sein `supervisor.log`) - und öffnet die Seite
Dateien dort (auf einem Host über SSH), wie `sandbox-ai list --folders` es dort sagt; was er nicht hat, ist ausgegraut,
mit dem Grund (ein gepacktes HOME einer gestoppten Sitzung: Fortsetzen entpackt es). Auf der Seite *Verbindungen* heißt
eine erlaubte Verbindung, die der Host nicht herstellen konnte (abgelehnt, keine Antwort, zurückgesetzt,
unerreichbar), *failed* und steht in Bernstein, nie als Abweisung, die Adresse mit dem Namen des erlaubten Hosts; eine
Abweisung, deren Ziel später im Lauf erlaubt wurde, sagt „- bevor es um ZEIT erlaubt wurde“. Die Spalte *Limit / Rest* nennt, was das
Konto oder der API-Schlüssel hatte, als die Antwort kam (die 5-Stunden- und Wochenfenster eines Plans mit dem genutzten Anteil,
die Minuten-Kontingente eines Schlüssels, die Zeit des Resets; `sandbox-ai llm limits`); eine mit 429 abgelehnte Anfrage nennt
das Limit und wann es zurückgesetzt wird.

*Neu aus Vorlage…* auf dem Board (und die Seite *Ausgangspunkt* des Assistenten) bietet fertige Boards in einer
Galerie: je Vorlage eine Karte mit einem Bild des Graphen im aktuellen Farbschema, Beschreibung, Schwierigkeit,
Sicherheitswertung und der Zahl der auszufüllenden Werte; mit Suche, Enter oder Doppelklick legt sie an, fertig
angeordnet. Die Kategorien: Einfach (offline, Entwicklung, Review nur lesend), Entwicklung (Web-App mit Datenbank
auf diesem Rechner, Systemprogrammierung), Recherche (Web-Recherche mit Such- und Fetch-MCP-Servern des Projekts,
Browser-Automatisierung, Binäranalyse offline), lokale und entfernte LLMs (nur lokales Modell, entferntes vLLM hinter
Tailscale, Cloud und lokal mit OpenCode, lokale OpenAI-kompatible API), Privatsphäre und VPN (alles durch WireGuard, alles durch Tor, MCP-Server hinter
verschiedenen VPNs, interne Dienste nur im Tailnet, eigenes Subnetz mit nur lesendem Web) sowie Teams und Richtlinien
(strenge Regeln für GitHub, lang laufende Sitzung mit Grenzen und `--log-debug`, GPU-Workstation). Was nur Sie wissen,
ist ein Platzhalter (`<vpn:search>`, `<llm:local>`, `<mcp:browser>`, `<folder:samples>`): ein kurzes Formular bietet
die VPN-Profile aus `sandbox-ai vpn list --json`, die LLM-Server aus `sandbox-ai llm list --json` und die MCP-Server
an; *Später ausfüllen* lässt sie stehen, jeder ist dann ein Problem auf dem Board, und Übernehmen und Starten
verweigern, bis er ausgefüllt ist. Die Vorlagen von sandbox-ai folgen in Abschnitten nach dessen Kategorien, in
dessen Reihenfolge (*sandbox-ai: Entwicklung*, *Recherche & Web*, *Lokale LLMs*, *Sicherheitsanalyse*, *Forensik &
Reverse Engineering*, *Hardware & Geräte*, *Netzwerk*, *Datenschutz & Anonymität*, *Schreiben & Dokumentation*,
*Lernen, Spiele & Demos*, *sandbox-ai testen*), jeder mit seiner Beschreibung unter der Überschrift, mit den deutschen
Titeln und Beschreibungen von sandbox-ai. Eine Vorlage, die einem MCP-Server einen eigenen Ordner gibt (das Gedächtnis
von `coding-memory`, der Fall von `research-memory`), fragt ihn als Ordner ab, und die Vorbereitung des Starts fügt
diesen Server damit hinzu (`sandbox-ai mcp add engram --mount /data=ORDNER:rw`). Ein Ordner, den ein Katalog-Server
verlangt (`/work` von binwalk) und den der Start ihm nicht gibt, wird nicht abgefragt, wo das sandbox-ai des Hosts die
Ordner-Standards hat (0.1.214): `mcp add` gibt ihm dort seinen Standard - `/work` den Arbeitsordner des Starts, jeder
andere einen eigenen Ordner. Gefragt wird nur auf einem Host, dessen sandbox-ai sie noch nicht hat, oder für einen
Ordner, den der Start ohne Ordner nennt (geleert, `--mcp-mount NAME:/work=`, oder ein nicht ausgefüllter Ordner einer
Vorlage). *Als Vorlage speichern…* (auf dem
Board, in seinem Kontextmenü, im Menü Datei und in der Galerie) behält das Board als eigene Vorlage in
`~/.config/sandbox-ai/app/presets.json` (0600), unter *Meine Vorlagen*: Name, eine mehrzeilige Beschreibung, eine
Kategorie (die von sandbox-ai), Hinweise und standardmäßig seine Ordner und die ausgefüllten Werte - Services,
MCP-Server mit ihren Grenzen und Ordnern, LLM-Parameter, das Regelwerk, die Argumente des Agenten und die Anordnung.
Jeder Ordner (Arbeitsordner, Quellen der Einbindungen, der Ordner eines MCP-Servers) wird ein Platzhalter, bei der
nächsten Verwendung mit seinem jetzigen Pfad angeboten, und ein Hinweis nennt, was zu diesem Rechner gehört;
abgewählt bleiben die Arbeitsordner weg und jeder Ordner wird neu erfragt. Ein Board aus einer eigenen Vorlage ersetzt
diese (nach Rückfrage), außer abgewählt; *Umbenennen…* ändert Name, Beschreibung, Kategorie und Hinweise.
*Exportieren…* und *Importieren…* geben Vorlagen als JSON-Dateien weiter; ein Arbeitsordner darin ist immer nur ein
Platzhalter, nie ein fest eingetragener Pfad. Eine Vorlage enthält nie ein Geheimnis: eine importierte Datei
wird wie fremde Daten geprüft (Optionen mit dem Parser des Launchers, MCP-Definitionen und Regelsätze mit den
Prüfungen von sandbox-ai) und abgelehnt, wenn etwas wie ein Token oder Schlüssel aussieht oder sie eine Anmeldung
hineinkopieren würde.

**Operator-Modus.** *Operator-Modus* (Sitzungen: der Knopf und das Kontextmenü eines Starts; das Menü eines
Terminal-Tabs; das Agenten-Teil des Boards; das Tray; `sandbox-ai-app --operator NAME[@HOST]`) öffnet ein eigenes
Fenster für EINE Sandbox - eines pro Sandbox, mehrere zugleich, das Hauptfenster läuft weiter. Sein Titel nennt
Sandbox, Host, Agent und Sicherheitsmodus; die Leiste darunter hat immer ihre Fragen, *Anordnung*,
*Sicherheitsmodus*, ihren *Kill-Switch* und das *Notaus*. Die Leiste links klappt auf: *Agenten* (jeder Agent der
Sandbox in einem eigenen Bereich mit Aufgabenfeld; *Agent hinzufügen…* live in die Sandbox oder als Helfer, *Ein Team
daraus machen…*, *Mitglied hinzufügen…*, *Mitglied entfernen…*, *An alle senden*), *Dateien*, *Netzwerk*,
*Freigaben*, *Browser*, *Sicherheit*, *Ressourcen*, *Monitoring*, *Sitzung & Belege*. Bereiche (Agenten-Terminals,
eine Shell, der Browser, der Dateimanager nur auf ihren Ordnern, was sie erreichen darf, ihre offenen Fragen mit den
Tasten der Freigaben, ihr Verbindungslog, ihre Diagramme) lassen sich ziehen, teilen, als Tabs stapeln und lösen; die
Anordnung wird pro Sandbox gemerkt, *Anordnung* hat vier fertige. Ein sandbox-ai ohne die Befehle für Agenten zur
Laufzeit wird ausgegraut mit "bitte aktualisieren" gezeigt. Das Fenster zu schließen hält die Sandbox nie an.

Zweiundzwanzig Farbschemata stehen zur Wahl (Seite *System* oder *Alle Einstellungen…*), sofort wirksam für Fenster,
Navigation, Board und Terminals: wie das System, hell, dunkel, Hacker, Cyberpunk, Bernstein, Einhorn,
Windows 3.11 (auch dunkel), Windows 2000 (auch dunkel), Mac, Fallout und die Editor-Themes Solarized Dark und Light, Dracula, Nord, Gruvbox Dark, One Dark,
Catppuccin Mocha und Latte sowie Tokyo Night in ihren Original-Paletten. Jedes erfüllt die WCAG-Kontraste (Text
4,5:1, Rahmen 3:1); die Tests prüfen das. Wo eine Originalfarbe für Statustext unter 4,5:1 liegt, gilt der nächste
Ton derselben Farbe, der es erreicht (in `theme.py` vermerkt). *Alle Einstellungen… > Aussehen* wählt außerdem die
Schrift der Oberfläche und die Festbreitenschrift für Terminals, Code und Logs; nicht installierte Schriften
stehen als *nicht installiert* mit dem Paketnamen bzw. der Projektseite in der Liste - die App lädt keine
Schriften herunter.
Benachrichtigungen sind anfangs aus (*Einstellungen → Fenster*, *Benachrichtigungen anzeigen (Popups)*): Fragen
warten auf der Seite Freigaben, ihre Zahl steht in der Navigation und im Tray, und jede Benachrichtigung geht ins Log;
*Desktop-Benachrichtigungen der Sandboxen* wählt, was die Sandboxen selbst zeigen, solange die App nicht läuft
(`desktop_notifications` in den Vorgaben von sandbox-ai). Eingeschaltet folgen sie dem Design: ein Hinweis unten
rechts auf dem Bildschirm (auch wenn das Fenster im
Tray ist), Warnungen (eine neue Frage) in der Warnfarbe des Designs, Fehler (ein ausgelöster Canary) in seiner
Fehlerfarbe; Fehler bleiben, bis sie geschlossen werden. Unter Wayland, oder mit *Benachrichtigungen erscheinen:
als Benachrichtigungen des Desktops*, kommt die Benachrichtigung des Desktops.
