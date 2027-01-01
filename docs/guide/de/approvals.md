# Freigaben, Regelsätze und Warnungen

[English](../approvals.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Wie eine gesperrte Anfrage zur Frage wird, die Regelsätze, die erlauben, fragen oder verbieten, und die Warnungen.

**Auf dieser Seite**

- [Rückfragen und Browser-Anfragen](#rückfragen-und-browser-anfragen)
  - [Benachrichtigungen aufs Telefon (sandbox-ai notify)](#benachrichtigungen-aufs-telefon-sandbox-ai-notify)
  - [Kostengrenzen (sandbox-ai spend, --budget)](#kostengrenzen-sandbox-ai-spend---budget)
- [Regelwerke](#regelwerke)
  - [Probelauf: ein Regelwerk erst ausprobieren](#probelauf-ein-regelwerk-erst-ausprobieren)
  - [Fertige Regelwerke](#fertige-regelwerke)
- [Warnungen der Schutzmaßnahmen](#warnungen-der-schutzmaßnahmen)
  - [Verborgener Text in dem, was Agenten lesen](#verborgener-text-in-dem-was-agenten-lesen)
  - [Die Workspace-Durchsicht nach jedem Lauf](#die-workspace-durchsicht-nach-jedem-lauf)

**Auf einen Blick**

- **Fragen statt Scheitern:** mit eingeschaltetem Proxy (`--ask on`, die Vorgabe) wird eine Verbindung, ein Lookup, ein Push mit Warnungen, eine `ask`-Regel eines Regelwerks, ein Gerät oder eine zu öffnende URL zur Frage, die die Sandbox und den Prozess dahinter nennt.
- **Beantworten** in der Desktop-Benachrichtigung, auf der Seite Freigaben der App, in der Weboberfläche oder mit `sandbox-ai approvals`: einmal, für den Lauf oder immer erlauben; blockieren, oder immer blockieren. *Immer* gilt für das Projekt, in beide Richtungen.
- **Regelwerke** erlauben, fragen oder verbieten jede HTTP-Anfrage und jeden MCP-Tool-Aufruf; fertige liefert sandbox-ai mit ([Regelwerke](#regelwerke)).
- **Warnungen der Schutzmaßnahmen:** was die strengeren Prüfungen melden, verborgener Text in dem, was Agenten lesen, und die Workspace-Durchsicht nach jedem Lauf ([Warnungen](#warnungen-der-schutzmaßnahmen)).
- **Der Modus begrenzt die Antworten:** in `high` gilt eine Antwort höchstens für den Lauf, in `paranoid` nur einmal ([Sicherheit](security.md#sicherheitsmodi)).

## Rückfragen und Browser-Anfragen

Bei eingeschaltetem Proxy fragt eine Sandbox Sie, statt still zu scheitern (`--ask on`, der Standard). Was zur Frage wird:

| Frage zu | Einzelheiten |
|---|---|
| einer **Verbindung** | zu einem Ziel, das die Netzwerkoptionen nicht erlauben (gehalten, bis Sie antworten). Sie zeigt Adresse, Protokoll und den Servernamen, den der Agent in TLS oder im `Host`-Header sandte. Dieser Name ist die Behauptung des Agenten und nicht geprüft: Was Sie erlauben, ist die Adresse, bei jedem Protokoll außer SSH |
| einer **Namensabfrage** | eines nicht festgeschriebenen Namens (sofort abgelehnt; erlauben Sie ihn, löst sandbox-ai den Namen auf dem Host auf, schreibt seine öffentlichen Adressen fest und öffnet HTTPS dorthin, sodass der nächste Versuch des Agenten klappt). Ein Name, der nur auf private, Loopback- oder Link-Local-Adressen auflöst, wird abgelehnt: Erlauben Sie diese ausdrücklich mit `sandbox-ai net allow` |
| einem **Push** | den die Datenschutzprüfung durchlässt, zu dem sie aber Warnungen hat (Pushes mit blockierenden Funden werden ohne Frage abgelehnt) |
| einer **Anfrage** oder einem **MCP-Tool-Aufruf** | den eine `ask`-Regel hält (siehe [Regelwerke](#regelwerke)); höchstens für den Lauf genehmigt |
| einem **Gerät** | nach dem eine Geräteregel fragt, bevor es angehängt wird (beim Start, `sandbox-ai devices add` oder erneutem Einstecken; siehe [Hardware](environment.md#hardware-geräte-und-gpus)); höchstens für den Lauf genehmigt |
| dem **Öffnen einer URL** | in Ihrem Browser: `xdg-open`, `sensible-browser`, `x-www-browser`, `www-browser`, `open` und `$BROWSER` in der Sandbox bitten den Host, http(s)-URLs zu öffnen, eine Frage je URL (zum Beispiel die Login-Seite eines Werkzeugs). Nichts öffnet sich ohne Ihre Antwort; das Programm erfährt nur, dass Sie gefragt wurden. Eine Login-Seite, deren Callback an den eigenen Loopback der Sandbox geht (`redirect_uri=http://127.0.0.1:PORT/...`), bekommt diesen einen Callback in die Sandbox zurückgeleitet, wenn Sie sie öffnen (siehe [Logins in einer Sandbox](workspace.md#logins-in-einer-sandbox-device-codes-und-der-eine-weitergeleitete-callback)) |

Jede Frage nennt den Prozess dahinter, zum Beispiel `connect to 203.0.113.9:443 (tls), named example.org by the agent (not verified); asked by curl (pid 7, /usr/bin/curl) in claude-1a2b3c4d` (siehe [Logs](observe.md#egress--und-dateizugriffs-logs)). Wo sich kein Prozess nennen lässt, sagt sie warum: der Browser der Sitzung und der Verbindungs-Proxy von sandbox-ai (seine eigenen Abfragen, etwa die Prüfung, ob ein Zertifikat widerrufen ist) werden am Besitzer ihres Sockets erkannt (`asked by the session's browser`); ein Socket, der noch offen ist, dessen Prozess aber vom Container des Agenten aus nicht zu sehen ist (ein anderer Container der Sitzung oder ein Prozess, der sich nicht lesen lässt, wie ssh), sagt das mit seinem Benutzer, und "ended" heißt, dass sein Socket weg ist. Nach den eigenen Abfragen des Verbindungs-Proxys wird nie gefragt: ein Name, den kein Pin, keine Wildcard und kein `--dns` beantwortet, wird für ihn sofort abgewiesen (sein Widerrufsstatus ist dann unbekannt) und in `dns.jsonl` festgehalten, nie für den Agenten erlaubt.

Jede Frage erreicht Sie an drei Stellen: eine Desktop-Benachrichtigung, die App und die Befehle unten.

- **Die Benachrichtigung** (`notify-send`, wenn verfügbar) hat einen Titel, der die fragende Sandbox nennt (Lauf, Workspace, Sitzung). Mit libnotify 0.7.9 oder neuer hat sie Schaltflächen: **Einmal erlauben**, **Für diesen Lauf erlauben**, **Immer erlauben**, **Blockieren**, **Immer blockieren** (eine zu öffnende URL: **Öffnen**, **Ignorieren**). Eine Antwort, die die Richtlinie des Administrators, der Sicherheitsmodus des Laufs oder die Art der Frage ausschließt, entfällt, und die Benachrichtigung sagt warum.
- **Immer** wird für das Projekt gemerkt, in beide Richtungen: Was immer blockiert wird, wird bei jedem späteren Start ohne Frage abgelehnt, und es später immer zu erlauben hebt die Sperre auf.
- **Eine Frage, eine Meldung:** Solange die Desktop-App läuft oder die Weboberfläche eine Seite offen hat, die die Fragen dieses Rechners beobachtet, zeigt der Launcher keine eigene Desktop-Benachrichtigung (für eine Frage, eine zu öffnende URL, eine Schutzwarnung oder ein erreichtes Limit; der Alarm eines Canarys wird immer gezeigt). Er meldet sich 15 Sekunden nach dem letzten Beobachter wieder.
- **Solange niemand zusieht,** entscheidet `"desktop_notifications"` in `~/.config/sandbox-ai/defaults.json`, was die Launcher zeigen (`sandbox-ai defaults set desktop_notifications all|alarms|none`, die Standardwerte der Weboberfläche, Einstellungen > Fenster der App): `all` (Standard), `alarms` (nur der Alarm eines Canarys) oder `none`.
- **Die eigenen Popups der App** sind aus, bis Sie sie einschalten (Einstellungen, *Benachrichtigungen zeigen*); ihre Seite Freigaben listet die Fragen in jedem Fall.

Die Seite Freigaben der App hat zwei Tabs:

- *Fragen* (ihr Titel zählt die offenen, "Fragen (3)") hält eine Tabelle der Fragen jedes Hosts mit den Tabs *Offen*, *Erlaubt*, *Abgelehnt* (auch was ohne Frage abgelehnt wurde), *Zeitüberschreitung* und *Alle*. Eine Benachrichtigung öffnet sie, und die Antworttasten wirken nur dort.
- *Inspektion* zeigt je eine Sandbox: *Jetzt erlaubt* (was sie erreichen darf, mit den Spalten *Warum* und *Gilt für* und *Zurücknehmen…*, *Untaint…*, *Für spätere Starts behalten…*, *Als Text kopieren*; die Git-Logins, API-Schlüssel und Variablen, die ein Lauf im Lauf bekam, stehen dort auch und werden mit *Zurücknehmen…* zurückgenommen, eine Variable mit `secrets revoke`) und *Gemerkt* (was immer erlaubt oder blockiert ist, mit *Vergessen…*). Sitzungen › *Was sie erreichen darf…* öffnet Inspektion › Jetzt erlaubt.
- Eine neue Frage schaltet den Tab nie um.
- **Zweizeilig:** Die Listen zeigen einen langen Sandbox-Namen, eine URL oder eine Frage auf zwei Zeilen umbrochen; das Kästchen *Einzeilig (eingeklappt)* klappt sie auf eine Zeile ein (lange Texte gekürzt, der ganze Text beim Darüberfahren und unter *Details*), für den nächsten Start gemerkt.
- **Was eine Zeile sagt:** Eine Antwort, die der Host selbst gab, steht als `automatisch erlaubt (--ask allow)` oder `automatisch erlaubt (beim Start freigegeben: …)`, nie als Ihre; eine Antwort, die den Namen erlaubte, sagt es (`erlaubt (der Name cdn.example.com, für diesen Lauf)`). Der Verlauf zeigt Ortszeit und Geltungsbereich und Grund in der Sprache der App; **Antworten von** listet die Antworten eines Hosts in derselben Tabelle, und die Verbindungs- oder Namensfrage eines Hosts hat dieselben Details (was ihr Lauf zuvor mit dieser Adresse tat, auf diesem Host gelesen).

**Ein Knopf je Geltungsbereich.** Die Seite Freigaben der App, ihr Fragen-Fenster (über einem anderen Dialog), das Popup einer Frage und die Seite Freigaben der Weboberfläche beantworten ein Erlauben mit einem Knopf je Geltungsbereich, je ein Klick: dieselben drei Worte in der Desktop-Benachrichtigung, der Hilfe und den Ausgaben der CLI und der Hilfe.

| Knopf | Bedeutung |
|---|---|
| **Einmal erlauben** | genau diese Verbindung oder Anfrage (`--scope once`) |
| **Für diesen Lauf erlauben** | jede gleiche Anfrage, bis die Sandbox stoppt (`--scope run`) |
| **Immer erlauben** | dieses Projekt, auch seine späteren Starts: Spätere Starts und fortgesetzte Sitzungen werden nicht erneut gefragt (`--scope always`); eine Verbindung: ihr Name, wo ihr Zertifikat ihn beweist, sonst ihre Adresse |

- **Der Hauptknopf:** Ab der 2. Frage zu einem Namen ist *Namen erlauben* (für diesen Lauf) der Hauptknopf (hervorgehoben), bei einer anderen Verbindung oder Namensabfrage *Für diesen Lauf erlauben*, bei allem anderen *Einmal erlauben*. In der App behalten die Knöpfe Reihenfolge und Platz (der Toast listet den Hauptknopf zuerst).
- **Ein Geltungsbereich, den die Frage nicht bekommen kann,** ist ein deaktivierter Knopf, dessen Tooltip sagt warum (ein Popup lässt ihn weg): das `max_approval_scope` des Administrators, der Sicherheitsmodus des Laufs, ein Push, dessen Warnungen keine Regel nennen, eine Anfrage, ein Tool-Aufruf oder Gerät (höchstens für den Lauf; ein Push mit benannten Warnungen kann für sein Repository und diese Warnungen immer erlaubt werden), der Alarm eines Canarys oder eine zu öffnende Seite (einmal).
- **Dieser Rechner selbst** (seine eigenen Adressen; auf macOS auch der Weg der VM zum Loopback des Mac): Die Ports der Web-Oberfläche werden ohne Frage abgelehnt; jeder andere Port wird als `connect to THIS COMPUTER (its own services) at ...` gefragt, höchstens für den Lauf, nie Immer sperren.
- **Listen** kennzeichnen, was das Projekt behält: Eine Antwort Immer erlauben oder Immer sperren steht als `(always)` da (`"kept": "always"` in `--json`, wo `"remembers"` sagt, was sie behält).
- **Tasten und Klicks:**
  - In der App: Strg+Return (einmal), Strg+Umschalt+Return (für diesen Lauf), Strg+Umschalt+A (immer). Enter in der Liste antwortet mit dem Hauptknopf (hervorgehoben; bei mehreren gewählten Zeilen ihre Adressen, wie hervorgehoben: *Namen erlauben* beantwortet eine Frage), aber nur in einer Liste, die Sie selbst gewählt haben (ein Klick, Tab, die Taste der Fragen), nie in einem Fenster, das eben aufging (das Fragen-Fenster erscheint über einem Dialog, in den Sie vielleicht tippen). Das Fragen-Fenster hat keine Antwort als Standardknopf.
  - Der Text einer Benachrichtigung beantwortet beim Klick nichts (der der App, des Desktops, des Browsers): nur ihre Knöpfe.
  - In einer fokussierten Zeile der Webseite: Enter (die hervorgehobene Antwort), a, r, p, d und Escape (hebt die Auswahl der Zeile auf); eine Zeile ist nie von selbst fokussiert. Das Web bietet *Für diesen Lauf ablehnen* und *Einmal ablehnen* bei jeder Frage; seine Erklärungszeilen zeigt es nur mit *Erklärungen anzeigen* (Kopfzeile, standardmäßig aus).
- Der Hinweis nach einer Antwort nennt den Geltungsbereich. Eine Namensabfrage sagt, was ihre Antwort öffnet (HTTPS, Port 443, der Adressen des Namens), und eine spätere Frage zu einem anderen Port dieses Namens sagt, dass der Name nur für HTTPS freigegeben ist.

**Wie lange jede Antwort gilt** (Zelle für Zelle getestet in `tests/test_released_holds.py`; das Review `docs/reviews/released-holds-2026-11-27.md`):

- **Einmal erlauben** lässt bei einer Verbindung genau die Verbindung durch, die wartete; die nächste zu derselben Adresse und demselben Port fragt erneut. Eine Verbindung zu dieser Adresse, die einen anderen Server nennt (TLS-Name, Host), bekommt eine eigene Frage, auch während die erste wartet; ebenso eine spätere Anfrage auf der erlaubten Verbindung, deren Host eine andere Seite nennt (ein neuer Name dort, abgelehnt, solange Sie ihn nicht erlauben). Bei einem abgefragten Namen entspricht es *Für diesen Lauf erlauben*: Der Name bleibt für den Lauf festgeschrieben.
- **Für diesen Lauf erlauben** gilt, bis die Sandbox stoppt: jede spätere Verbindung zu dieser Adresse und diesem Port oder den Adressen des Namens auf HTTPS (TCP 443; ein anderer Port des Namens fragt), ohne Frage. Eine pausierte Sitzung behält es.
  - Eine gestoppte Sitzung, die fortgesetzt oder neu gestartet wird, ist ein neuer Lauf: Was ihr letzter Lauf für den Lauf freigab (Hosts, Namen, Adressen, Ports; beim Stopp nicht gespeichert), wird in einer Frage angeboten, *Diese für diesen Lauf erneut freigeben? [Y/n/choose]* (Fortsetzen und Neu starten der App und der Weboberfläche fragen dasselbe); ohne Terminal wird nichts erneut freigegeben, und eine Zeile nennt `--again`.
  - Stattdessen beim Stopp behalten (die Liste der Stopp-Frage, `sandbox-ai keep`, `net allow --keep`), ist es eine Startoption des Projekts.
- **Immer erlauben** ist das, und jeder spätere Start des Projekts bekommt es.
- `approvals deny ID`, `approvals ask-again ID`, `net revoke` und *Zurücknehmen…* von Jetzt erlaubt schließen es sofort: die nächste Verbindung wird abgelehnt oder erneut gefragt, und eine in diesem Moment offene endet ebenfalls. Der Kill-Switch gilt über allem Freigegebenen und gibt es zurück, wenn er aufgehoben wird.

```sh
sandbox-ai approvals list                     # ID  RUN  what is asked (open: waiting for your answer)
sandbox-ai approvals list --state timeout     # nobody answered in time: still open, an answer counts for the next try
sandbox-ai approvals list --state all [--json]   # open, timed out, allowed and refused (also --state allowed|refused)
sandbox-ai approvals list --state allowed --no-ended   # only the sandboxes that run: the answers of ended runs are listed too (marked ended, 30 days)
sandbox-ai approvals watch [--json] [--since STAMP] [--timeout SECONDS]   # a long poll: waits (at most 25 s) until the questions or their states differ from STAMP, then prints what `list --state all --json` prints as {"stamp", "entries"}; the app asks another host this way: one SSH command per change instead of one every 5 s
sandbox-ai approvals show ID                  # one question in full: a tool call's arguments (MCP or the agent's own) as the call will send them
sandbox-ai approvals allow ID --scope run     # once (default), run, always
sandbox-ai approvals allow ID --no-open       # a browser question: allowed, the page not opened on this host (open it where you are)
sandbox-ai approvals allow ID --name --scope run   # a connection's NAME, not only its address: every address that proves to be it
sandbox-ai approvals allow ID --every-address --scope run   # der NAME einer Verbindung an jeder Adresse, bis die Sandbox stoppt, wo die Frage es anbietet (die eines CDN): jede Verbindung zeigt das Zertifikat des Namens
sandbox-ai approvals allow ID --mirrors        # die Frage einer Werkbank (--service bench) nach einer Paketquelle: jede Quelle von Debian, PyPI, npm und crates.io, bis die Sandbox stoppt
sandbox-ai approvals allow ID --domain [DOMAIN] [--scope run|always] [--yes]   # its domain and every name below it (as net allow --allow-domain)
sandbox-ai approvals allow ID --private      # eine Namensauflösung, deren Name nur auf diesen Host, Ihr Netz oder ein VPN zeigt (nas.lan): trotzdem geöffnet, wie net allow --allow-host NAME (ohne die Option im Terminal gefragt)
sandbox-ai approvals deny ID [--scope once|always] # default: not asked again in this run; always: blocked for the project
sandbox-ai approvals allow|deny ID --open-only  # nur solange sie noch offen ist: eine inzwischen anderswo gegebene Antwort bleibt ("no open question")
sandbox-ai approvals history [RUN]            # questions and their answers
sandbox-ai approvals remembered [--json]      # what is allowed/blocked always, per project: name or address, how, when, from which question
sandbox-ai approvals forget PROJECT ENTRY     # forget one (a host name, IP:PORT, domain:DOMAIN kept from a question)
sandbox-ai approvals blocked [RUN] [--limit N] [--json]   # what a running sandbox (and its MCP servers, helpers) was refused, newest first: why, by which process, what to do
sandbox-ai approvals decided [RUN] [--json]   # the decisions a running sandbox remembers for the run, and its questions that timed out
sandbox-ai approvals allow ID                 # on a question answered already: allowed for the rest of the run (--scope run, the default there)
sandbox-ai approvals deny ID                  # ... denied for the rest of the run, without a question
sandbox-ai approvals ask-again ID             # ... the run forgets its decision: the next try is asked again
sandbox-ai approvals allow ID --scope always  # ... a request or MCP tool call: an exception rule (see below); a connection or lookup: net allow --keep
sandbox-ai approvals allow --all [--run RUN] [--only ID,...] [--scope once|run|always] [--json]   # every open question of RUN (else of every sandbox), each as its own allow answers it; a canary's alarm, a page to open and a known malicious package are left to you; --only: just those questions (the app names the ones you were shown, so a question that came in after is not allowed)
sandbox-ai approvals deny --all [--run RUN] [--scope run|once|always] [--json]    # every open question refused (default: for the run)
sandbox-ai approvals kinds RUN young-packages=deny new-packages=deny pushes=deny  # refused from now on without a question (=ask takes it back)
sandbox-ai approvals all RUN on|off [--scope PATTERNS|all] [--json]   # --pentest-all im Lauf, für den Scope des Laufs oder seine eigenen Ziele (--scope all: jeder Host; ein Lauf ohne eigene Ziele fragt im Terminal nach jedem Host, die App auch): keine Anfragefilterung durch den Proxy (jede Anfrage weiter protokolliert); welche Ziele er erreicht, bleibt
```

- **Eine ganze Sandbox auf einmal.** Die Seite Freigaben der App hat neben dem Host eine Auswahl Sandbox (sie filtert die Rückfragen, die Tabs der beantworteten, das ohne Rückfrage Abgelehnte und Jetzt erlaubt) und vier Schaltflächen für die gewählte Sandbox oder für jede Sandbox des gewählten Hosts: *Alle offenen Rückfragen erlauben…* (mit Rückfrage) und *Alle offenen Rückfragen ablehnen* sind `approvals allow|deny --all [--run RUN] --scope S` (ein Erlauben hängt `--only ID,…` an, die Rückfragen, die der Dialog aufgelistet hat: eine, die die Sandbox während des Lesens stellt, bleibt offen; auf einem anderen Host über SSH; ein älteres sandbox-ai dort wird zum Aktualisieren aufgefordert), *Alles Neue sperren* und *Zu allem Neuen wieder fragen* sind `approvals kinds RUN young-packages=deny new-packages=deny pushes=deny` (`=ask`). Jede nennt, wie viele sie beantwortet hat, bietet Rückgängig an, wo es geht, und steht auch im Rechtsklick-Menü. Für Verbindungen und Namensauflösungen gibt es keine Entscheidung für eine ganze Art: Sie werden weiter einzeln gefragt (der Kill-Switch kappt das Netzwerk sofort).

**Antworten überleben ihren Lauf.** Die Tabs Erlaubt, Abgelehnt und Zeitüberschreitung der Seite Freigaben von App und Weboberfläche und `approvals list --state allowed|refused|timeout|all [--json]` behalten die Antworten beendeter Läufe 30 Tage (höchstens die neuesten 200 Läufe, je mit ihren neuesten 200 Antworten).

- Sie sind in der App ausgegraut und als `ended` markiert (`"ended": true` im JSON), mit dem Namen der Sitzung; nur was auf eine laufende Sandbox wirkt (Erlauben, Ablehnen, Erneut fragen, Zurücknehmen), wird für sie nicht angeboten.
- sandbox-ai selbst schreibt sie ins Zustandsverzeichnis (`approvals-ended/`, eine Datei je Lauf), wenn der Lauf endet, nie die Sandbox. Sie halten, was die Live-Liste zeigte (keine vollständigen Tool-Aufruf-Argumente); die tägliche Verdichtung entfernt Älteres.
- `--no-ended` lässt sie weg. Was Sie *immer* erlaubt haben, bleibt in Inspektion > Gemerkt.

**Zeitüberschreitung: Eine Anfrage wartet bis zu 60 Sekunden auf Ihre Antwort** (`--ask-timeout SECONDS`, 5-3600, bei einem Start, in den Optionen der Projektdatei, als `ask_timeout` in `~/.config/sandbox-ai/defaults.json` oder in Einstellungen > Abfrage der App).

- Ohne Antwort bis dahin scheitert dieser Versuch (der Agent bekommt gesagt "not answered yet - the human may still allow it; retry later"), und die Frage **bleibt offen**: `approvals list --state timeout`, der Tab Zeitüberschreitung der Seite Freigaben.
- Beantworten Sie sie, wann Sie dazu kommen: Ein Erlauben gilt sofort für den nächsten Versuch der Anfrage (für den Lauf: das Ziel wird jetzt geöffnet; einmal: für den nächsten Versuch gehalten; ein Name wird für den Lauf festgeschrieben), und der nächste Versuch derselben Anfrage wartet wieder auf dieselbe Frage, statt eine neue zu stellen.
- Nichts wird sofort abgelehnt, weil es unbeantwortet ist (bis 0.1.98 wurde dieselbe Anfrage 2 Minuten lang ohne Frage abgelehnt, und das ließ sich nicht zurücknehmen).
- Ihre eigenen Antworten behalten ihren Geltungsbereich: Ein Ablehnen (`run`, der Standard) wird in diesem Lauf nicht erneut gefragt.
- Jede Antwort lässt sich ändern, solange die Sandbox läuft: auf der Seite Freigaben (Erlaubt, Abgelehnt) oder mit `sandbox-ai approvals allow ID`, `deny ID` und `ask-again ID` auf die beantwortete Frage (für den Lauf oder `--scope always`, wo das gehalten wird). Wo der Lauf höchstens einmal freigibt, bietet ein Erlauben an, erneut zu fragen; ein Ablehnen von etwas, das das Projekt immer erlaubt, bietet an, es dort auch zu vergessen; `approvals history` eines beendeten Starts bietet die `activity` seines letzten Laufs an (einmal im Terminal gefragt, `--fix` ohne Frage). Ein Ablehnen oder Erneut fragen bei etwas, das Sie erlaubt hatten, schließt es wieder: Die Adresse wird ab dann abgelehnt, ein Name entfestgeschrieben und seine Adressen geschlossen (eine in diesem Moment offene Verbindung endet ebenfalls).

**Namen, die es nicht gibt**

- Ein Name wird auf diesem Host nie abgefragt, bevor Sie ihn erlauben (eine Abfrage ist selbst ein Weg nach draußen).
- Ein reservierter Name, den es nie gibt (`*.example`, `*.invalid`, `*.test`, `*.localhost`, RFC 2606/6761; nicht example.com), wird gar nicht gefragt: Seine Abfrage wird sofort abgelehnt, und `approvals blocked` sagt warum.
- Jeder andere Name, den Sie erlauben und den es dann nicht gibt (kein solcher Name, keine Adresse), schließt seine Frage: für den Lauf abgelehnt, nichts geöffnet, nichts für das Projekt gehalten (`--scope always` sagt es), und `approvals allow` sagt es in einer Zeile mit Exit-Status 0; `ask-again ID` nimmt es zurück, sobald es den Namen gibt. Eine Abfrage, die vorerst scheiterte (kein Netz, ein Timeout), lässt die Frage offen, und der Fehler sagt, es erneut zu versuchen.

**Wie Antworten angewendet werden.** Antworten gehen über ihren Control-Socket an den Supervisor der Sandbox, den nur Sie erreichen (ein Prozess der Sandbox wird abgelehnt).

- Ein Erlauben für den Lauf wird abgelehnt, wo der Sicherheitsmodus oder die Richtlinie des Administrators nur einmal genehmigt. Eine so erlaubte Verbindung bleibt innerhalb der Netze der Richtlinie. Solange der Kill-Switch den Lauf kappt, wird festgehalten, was Sie erlauben, bleibt aber gekappt, bis die Kappung aufgehoben wird.
- `allow ID --scope always` auf eine Anfrage oder einen MCP-Tool-Aufruf schreibt eine Ausnahmeregel (genau diese Methode, dieser Host und Pfad oder dieser Server und dieses Tool) zuerst in das Regelwerk, das ihn hielt: Ihre eigene `rules.json` an Ort und Stelle (der laufende Start liest sie sofort neu), das eigene Regelwerk des Projekts in seine vertraute `.sandbox-ai.json` (ab dem nächsten Start). Das Regelwerk eines Presets oder eines anderen wird nie geändert: Eine Kopie von Ihnen mit der Ausnahme geht nach `~/.config/sandbox-ai/rules/`, die ein Start nur an seiner Stelle nutzt. Jedes Regelwerk entscheidet für sich und die strengste Entscheidung gewinnt, eine Regel von Ihnen daneben könnte es also nicht erweitern.
- Die Netzwerkeinstellungen (`--allow-host`, die Teile Netzwerk und VPN des Boards) öffnen Ziele; sie ändern nicht, was ein Regelwerk über die Anfragen dorthin entscheidet: Eine Anfrage, nach der ein Regelwerk fragt, wird gefragt, auch wenn ihr Host erlaubt ist.

**Was jeder Geltungsbereich bei einer Verbindung tut**

- `once` erlaubt die Verbindung, die fragte, und die, die auf dieselbe Frage warteten: Jede andere Verbindung zu dieser Adresse (das Programm eines anderen, ein anderer Name an derselben Adresse) wird für sich gefragt. Die Firewall öffnet Adresse und Port 30 Sekunden lang, damit die eigene Verbindung des Proxys durchkommt (mit `--no-proxy` ist diese Regel alles, und die Adresse ist der Sandbox in diesen Sekunden offen).
- `run` bis die Sandbox endet.
- `always` auch jeder spätere Start desselben Projekts (bei einer Abfrage der Name; bei einer Verbindung der Name, wenn er bewiesen werden kann, sonst die Adresse, siehe unten; gehalten in `~/.config/sandbox-ai/approved.json`, sobald die Sandbox die Antwort angewendet hat; entfernen Sie dort Einträge, um sie zu vergessen; der Launcher nennt die, die er hinzufügt).
- URLs mit Benutzerteil (`https://github.com@evil.example/`) werden abgelehnt, und jede URL-Frage nennt den Host, den sie öffnet.
- Eine `once` erlaubte Abfrage bleibt für den Lauf festgeschrieben. Ein Push wird höchstens für den Lauf genehmigt, außer *Immer erlauben* eines Pushes mit Datenschutz-Warnungen, das sein Repository und seine Warnungen merkt ([Datenschutzprüfung](observe.md#datenschutzprüfung-vor-dem-veröffentlichen)).
- Höchstens 20 Fragen sind zugleich offen, und 500 werden je Lauf gestellt; darüber hinaus lehnt die Sandbox ab, ohne zu fragen.
- Alles, was der Agent wählte (Namen, URLs, Refs), wird mit maskierten Steuerzeichen und Nicht-ASCII gezeigt, damit er keine Zeilen in der Liste vortäuschen kann.

**Ein MCP-Tool-Aufruf wird vor dem Erlauben ganz gezeigt.** Die Zeile seiner Frage hält eine Kurzform der Argumente (300 Zeichen); seine Einzelheiten tragen alle: schön formatiertes JSON genau des Werts, den das Relay weitergibt (es leitet den Aufruf aus diesem Wert neu kodiert weiter), Zugangsdaten geschwärzt, bis zu 64 KiB.

- Ein größerer Aufruf wird ohne Frage abgelehnt (niemand kann genehmigen, was er nicht lesen kann), nie abgeschnitten gezeigt; eine Antwort für den Lauf deckt ihn weiter. Die Zeile sagt, wenn sie die Argumente kürzte.
- `sandbox-ai approvals show ID` gibt sie ganz aus; `approvals list --json` hat sie als `details` (`details_whole`: Die Zeile zeigt sie auch ganz); die Seite Freigaben und das Fragen-Fenster der App zeigen sie unter der Liste (von selbst geöffnet, wo die Zeile sie kürzt); die Weboberfläche in der Zeile (ein details-Element, offen, wo gekürzt). Eine Desktop-Benachrichtigung, die sie nicht ganz zeigen kann, bietet kein Erlauben, nur wo man sie liest.
- Zeilenumbrüche bleiben; jedes andere nicht druckbare Zeichen (ein Bidi-Override, ein Zero-Width-Space) wird als sein JSON-Escape gezeigt.
- Eine Antwort ist an den Aufruf gebunden, den ihre Frage zeigte: Ein Aufruf desselben Tools mit anderen Argumenten, gemacht, während einer gefragt wird, bekommt eine eigene Frage (eine Antwort für den Lauf erlaubt das Tool für den Lauf, wie bisher).
- Eine Frage zu einem eigenen Tool des Agenten (eine `tool`-Regel, die ask sagt, für Bash, Edit, Write ...) wird genauso gezeigt: Ihre Einzelheiten tragen die Argumente genau so, wie der Agent sie ausführen wird (der Hook sendet sie aus der eigenen Nachricht des Agenten, ein für die Regeln zu großer Wert eingeschlossen), auch mit geschwärzten Geheimniswerten des Laufs, jenseits von 64 KiB ebenso abgelehnt und ebenso an den Aufruf gebunden. Eine Frage, die niemand beantwortete, lehnt ihren Aufruf eine Weile ab; nur diesen Aufruf, nicht die Aufrufe des Tools mit anderen Argumenten.
- Telemetrie-Hosts, die die Agenten im Hintergrund kontaktieren (`statsig.com`, `sentry.io` und ähnliche), werden ohne Frage abgelehnt. `--ask off` lehnt alles ab, was die Optionen nicht erlauben, wie bisher; `--no-proxy` und `--offline` fragen nichts.

**`--ask allow`: jede Frage erlauben.** Eine mit `--ask allow` gestartete Sandbox fragt niemanden: Der Launcher beantwortet jede Frage sofort mit *erlauben*, für den Lauf, wie Ihre Antwort angewendet würde (ein Name wird auf dem Host aufgelöst und festgeschrieben, eine URL in Ihrem Browser geöffnet), und hält es als `allowed automatically (--ask allow)` in `sandbox-ai approvals history`, im Verbindungs-Log und in `sandbox-ai logs` fest.

- **So beantwortet:** Verbindungen und Abfragen, die die Optionen nicht erlauben, Pushes mit Datenschutz-Warnungen, Anfragen, MCP- und Tool-Aufrufe, die eine `ask`-Regel hält (auch die Schreibzugriffe, nach denen der Modus `high` fragt, und die Aufrufe eines getaintet Laufs), Geräte, nach denen eine Geräteregel fragt, und URLs, die in Ihrem Browser zu öffnen sind.
- Nichts wird über den Lauf hinaus gemerkt (nie *immer*), und Antworten bleiben im Geltungsbereich, den die Richtlinie des Administrators und der Sicherheitsmodus erlauben (`paranoid`: einmal, eine Abfrage dort wird also sofort abgelehnt).
- **Unverändert:** was Regeln verweigern, die blockierenden Funde der Datenschutzprüfung, was Sie immer blockiert haben, die ohne Frage abgelehnten Telemetrie-Hosts und die Grenzen von 20 offenen und 500 Fragen je Lauf. Der Alarm eines Canarys (eine Köderdatei gelesen: die Sandbox wird pausiert) wartet weiter auf Sie, ebenso eine URL, die ein Canary-Token des Laufs trägt; eine Abfrage eines Namens mit Canary-Token, außerhalb des `allow_hosts` des Administrators oder ohne öffentliche Adresse wird sofort abgelehnt.
- Der Start sagt all das in einer Warnung; `sandbox-ai list`, die App und die Weboberfläche markieren einen solchen Start (`list`: MODE `ask allow`, rot; App und Weboberfläche: `asks nothing, allows every question`).
- Ein von Ihnen gewählter Sicherheitsmodus (`--mode high`, die Projektdatei, `defaults.json`) zusammen mit `--ask allow` bekommt seine Fragen ebenfalls beantwortet (der Start warnt); wo eine Untergrenze den strengen Modus wählte (das `min_mode` des Administrators, der Modus eines Presets, `--mode-at-least`), wird `--ask allow` abgelehnt.
- In einer Projektdatei oder einem Preset wird es in der Vertrauensprüfung als abschwächend markiert; der Administrator kann es verbieten (`"forbid": ["--ask=allow"]`). Nur die eigenen Optionen des Starts setzen es: Nichts in der Sandbox kann es (`sandbox-ai net allow` hat keine solche Option).

Die Fragen liegen im Control-Verzeichnis des Laufs (unter `$XDG_RUNTIME_DIR`), das der Agent nicht sehen kann; nur Prozesse Ihres eigenen Benutzers können antworten.

**Was "Immer erlauben" bei einer Verbindung hält.** Der Name in einer Verbindungsfrage (TLS-Servername oder `Host`-Header) ist, was der Agent sandte, sandbox-ai merkt sich den Namen also nur, wenn es ihn beweisen kann; sonst merkt es die Adresse. Jede Frage sagt, was es sein wird:

| Die Frage sagt | Bedeutung |
|---|---|
| `Allow always: api.example.com (verified by its certificate)` oder `(verified: sandbox-ai pinned it to this address)` | sandbox-ai hat diesen Namen selbst auf diese Adresse festgeschrieben, oder ein Zertifikat, das der Proxy früher im Lauf prüfte, gilt dafür |
| `Allow always: api.example.com if its certificate proves it on this connection, else 203.0.113.7:443 (address only)` | die genehmigte Verbindung entscheidet. Der Proxy prüft das Zertifikat des echten Servers gegen die CAs des Systems; gilt es für den Namen, wird der Name gemerkt; wenn nicht (ein Zertifikat für einen anderen Namen, ein Wildcard, das ihn nicht deckt, keine Verbindung binnen 15 Sekunden), die Adresse |
| `Allow always: 203.0.113.7:443 (address only: …)` | nichts kann einen Namen beweisen: kein Name gesendet oder er ist eine Adresse; die Verbindung ist kein TLS oder nicht zu Port 443; die Adresse ist nicht öffentlich; der Host steht unter `--no-inspect` |

- Das Zertifikat wird nie geprüft, bevor Sie antworten, weil das den vom Agenten gewählten Servernamen ohne Ihre Genehmigung an die vom Agenten gewählte Adresse sendete.
- Einen Namen, den das Zertifikat der genehmigten Verbindung beweist, gibt sandbox-ai auch für den Rest des Laufs frei, wie *Namen erlauben* für diesen Lauf (seine Adressen vom Resolver dieses Hosts geöffnet, festgeschrieben; Richtlinie, Sicherheitsmodus und Canaries des Laufs erneut geprüft): jede andere Adresse, die sich als dieser Name erweist, passiert ohne Frage, jeder andere Name an der Adresse wird weiter gefragt. Eine Antwort, die nach dem Zeitablauf der Frage kam, beweist der nächste Versuch der Anfrage. *Für diesen Lauf erlauben* öffnet nur die Adresse (und den Namen, den die Frage dort zeigte, damit ihre Verbindung nicht noch einmal nach ihm fragt; eine Verbindung mit einem anderen Namen, die derweil an der Adresse wartete, wird nach ihrem Namen gefragt); für jede Adresse eines Namens gibt es *Namen erlauben*. Ein Name, der aus einer Frage nach einem neuen Namen auf einer von Ihnen geöffneten Adresse immer erlaubt wird, wird ebenso freigegeben, mit dem Hinweis, dass er nur das Wort des Agenten ist: Seine anderen Adressen passieren nur, wo sie ihn beweisen.
- Ein gemerkter Name wird bei späteren Starts wie `--allow-host` geöffnet (HTTPS zu den Adressen, auf die er dann auflöst), er funktioniert also weiter, wenn der Dienst auf neue Adressen zieht. Nur öffentliche Adressen oder Adressen im `allow_within` des Administrators werden geöffnet. Ein Name, der auf etwas anderes auflöst (ein Dienst ins LAN gezogen, DNS-Rebinding) oder nicht mehr auflöst, wird mit Hinweis ausgelassen; der Start geht weiter.
- Namen, die die Richtlinie des Administrators nicht in `allow_hosts` listet, werden als Adresse gemerkt.
- `sandbox-ai approvals remembered` zeigt je Eintrag, ob er ein Name oder eine Adresse ist, wie ein Name verifiziert wurde, wann er hinzukam und aus welcher Frage.

**Eine Verbindung zu einer Adresse, über die niemand entschieden hat (das SYN-Tor).** Die Verbindung wartet im Aufbau und kommt nie zustande, während Sie gefragt werden; Ablehnen antwortet mit einem Reset (ein geschlossener Port).

- Die Frage nennt Adresse und Port und, wenn das eigene DNS dieses Laufs für die Adresse kürzlich geantwortet hat, den nachgeschlagenen Namen als Hinweis: `104.18.32.7:443; from this run's DNS: api.example.com (a hint, not a proof)` (bis zu 3 Namen, dann `and N more`; maskiert, der Agent hat sie gewählt).
- Erlauben öffnet Adresse und Port, nie den Namen. Den Namen, den die Verbindung wirklich verlangt (ihr TLS-Servername), prüft der Proxy, wenn sie ankommt: ein neuer Name auf der Adresse wird erneut gefragt. Kein Hinweis: feste Adresse, echtes DNS (`--dns`, `--nameserver`), DoH.
- Mit einem Wildcard und echtem DNS ist das Tor für den Lauf aus (einmal beim Start gesagt): Beim Handschlag wird nichts gefragt oder abgelehnt; der Proxy entscheidet.

**Namen erlauben.** Wo der Name einer Verbindung bewiesen werden kann (durch ihr Zertifikat auf dieser Verbindung oder, bei ungeöffnetem TLS und einfachem HTTP, durch den Resolver dieses Hosts, wenn Sie antworten), bietet die Frage auch den Namen an: *Namen erlauben* einmal, bis diese Sandbox stoppt (eine gestoppte Sitzung fragt beim Fortsetzen erneut) oder immer (`sandbox-ai approvals allow ID --name [--scope once|run|always]`; die Seite Freigaben der App, ihr Fragen-Fenster und die Benachrichtigung, die Seite Freigaben der Weboberfläche, die Knöpfe der Desktop-Benachrichtigung bis es stoppt und immer).

- Bis die Sandbox stoppt, wird er freigegeben, wie `--allow-host NAME` es tut (hier aufgelöst, festgeschrieben), und jede andere Adresse, die sich als er erweist, passiert ohne Frage (siehe [Adressen eines freigegebenen Namens](network.md#netzwerkregeln)). Immer behält den Namen auch für das Projekt. Eine Antwort beendet die Fragen zu diesem Namen.
- Die Frage sagt, wie er bewiesen würde (`Allow the name: cdn.example.com at every address that proves to be it (its certificate, checked on this connection)`).
- Er wird nicht angeboten für eine private Adresse, einen anderen Port, einen Namen, der eine Adresse ist, oder mit `--address-by-name ask`. Ein Wildcard wird nie als Antwort-Knopf angeboten: Die Domain ist Ihre eigene Wahl aus dem Rechtsklick-Menü (unten).

**Mehr freigeben (Rechtsklick auf eine Frage).** Derselbe Name kommt oft an einer anderen Adresse wieder (ein CDN). Die Frage sagt es dann und zählt je Adresse: `cdn.example.com again, at another address: use Allow the name to end these questions (the 4th address for this name)`, oder `again at this address ... (the 2nd question for it at this address)`, wenn dieselbe Adresse noch einmal gefragt wird (eine Adresse wie `127.0.0.1` ist kein Name und wird nie gezählt). An einem Port, den ein Name nicht öffnet (ein Name öffnet nur HTTPS, Port 443), sagt sie stattdessen `this address has to be allowed itself`. Ab der 2. Frage zu einem Namen ist *Namen erlauben* für diesen Lauf die Hauptantwort (hervorgehoben; Enter in der Liste, der erste Knopf der Benachrichtigung; der Freigaben-Bereich des Operators hat den Knopf auch). *Einmal erlauben* und *Für diesen Lauf erlauben* daneben öffnen nur diese Adresse; *Immer erlauben* merkt den Namen und gibt ihn für den Lauf frei, wo sein Zertifikat ihn auf der genehmigten Verbindung beweist, sonst die Adresse (der Tooltip jedes Knopfs sagt, was). Ein Name öffnet nur HTTPS (Port 443): An einem anderen Port verspricht ihn kein Knopf. Eine Frage, die eine Freigabe schloss, während sie wartete, steht als `durch eine Freigabe inzwischen erlaubt (nicht beantwortet)` in der Liste, nicht als Ihre Antwort; eine Frage, die ein erneuter Versuch wieder öffnete, behält, wann sie zuerst gefragt wurde (ihr Countdown läuft ab dem Versuch), und die offenen Fragen stehen in der Reihenfolge, in der sie gefragt wurden. Ein Rechtsklick auf eine Frage (auf der Seite Freigaben der App, in ihrem Fragen-Fenster und im Freigaben-Bereich des Operators, auch auf eine beantwortete) bietet *Mehr freigeben* dort, wo *Namen erlauben* stand:

- *Alle Adressen von NAME* (einmal, für diesen Lauf, immer): der Eintrag des Knopfs *Namen erlauben*. Ein Name, den der Agent nur behauptet (nichts beweist ihn jetzt für diese Verbindung), wird für den Lauf oder immer freigegeben, nie einmal: Seine Adressen vom Resolver dieses Hosts werden geöffnet (HTTPS), und diese und jede spätere Verbindung passiert nur, wo sie den Namen beweist. Nichts passiert auf die Behauptung allein (`sandbox-ai approvals allow ID --name --scope run`).
- *Die Domain DOMAIN und jeder Name darunter* (für diesen Lauf, immer): ein Eintrag je Ebene (für `a.b.cdn.example.com`: `b.cdn.example.com`, `cdn.example.com`, `example.com`); nie ein öffentliches Suffix (`co.uk`, `github.io`). Zuerst gefragt, mit dem, was es öffnet; unterhalb eines geteilten Dienstes (`someone.github.io`) wird auch sein Risiko gefragt. Es tut, was `sandbox-ai net allow RUN --allow-domain DOMAIN` tut (`sandbox-ai approvals allow ID --domain [DOMAIN]`; Standard: die registrierbare Domain; `--yes` bestätigt das Risiko eines geteilten Dienstes). Immer: `--keep`, es geht also in die vertraute `.sandbox-ai.json` des Projekts (`approved.json` nimmt kein Wildcard).
- *Eine Freigabe hinzufügen…*: der Dialog *Erlauben…* der Seite Sitzungen für den Lauf der Frage, gefüllt mit dem Namen (Port 443) oder der Adresse und dem Port.

- Eine nackte Adresse bietet nur *Eine Freigabe hinzufügen…*. Die wartende Verbindung geht weiter, sobald eine Freigabe sie deckt (auch eine inzwischen mit `sandbox-ai net allow` gemachte), statt in ein Timeout zu laufen; ein Name nur, wo die Verbindung ihn beweist.
- `net show` und *Jetzt erlaubt* listen sie (`example.com and below, released from a question`); *Zurücknehmen* (`net revoke RUN --allow-domain example.com`) nimmt sie für den Lauf zurück; `sandbox-ai approvals forget PROJECT domain:example.com` (*Gemerkt* der App: *Vergessen…*, *Gemerkte Antworten* im Web) nimmt sie für spätere Starts aus der Projektdatei, nur solange diese Datei die ist, der Sie vertraut haben.
- Die Weboberfläche hat dasselbe unter *Mehr freigeben* am Ende der Zeile der Frage; eine Desktop-Benachrichtigung behält ihre wenigen Knöpfe.

### Benachrichtigungen aufs Telefon (sandbox-ai notify)

Fern vom Rechner kann eine Frage oder ein Alarm Ihr Telefon erreichen: über [ntfy](https://ntfy.sh) (jeder Server, standardmäßig `ntfy.sh`), einen Telegram-Bot, WhatsApp (die WhatsApp Business Cloud API) oder einen eigenen Webhook (ein HTTPS-POST von JSON). Die Nachrichten werden vom Host durch den Launcher oder den Supervisor einer Sitzung gesendet, nie aus einer Sandbox: Nichts darin kann sie auslösen, ändern oder lesen.

```sh
sandbox-ai secrets set NTFY_TOKEN                     # tokens only as secrets (optional for ntfy)
sandbox-ai notify add phone --ntfy https://ntfy.sh/a-long-random-topic-4f9c2 [--token-secret NTFY_TOKEN]
sandbox-ai notify add tg --telegram --bot-token-secret TG_BOT --chat 123456789
sandbox-ai notify add wa --whatsapp --phone-id 1065... --token-secret WA_TOKEN --recipient +4917... \
    --template sandbox_alert [--language de]          # [--api URL]: another Graph API version or Bot API server
sandbox-ai notify add hook --webhook https://hooks.example.org/in [--token-secret S]   # or --webhook-secret S
sandbox-ai notify add phone ... --events questions,alarms,run-failed --when always --detail minimal \
    --quiet 22:00-07:00 --rate 120                    # the same name again replaces a channel
sandbox-ai notify list [--json]                       # channels, their events and how the last message went
sandbox-ai notify test phone                          # send a test message now
sandbox-ai notify remove phone
sandbox-ai notify link https://web.example.org:8443   # the web interface's address in the messages (--none: none)
sandbox-ai notify events                              # what each event is
```

| Option | Wirkung |
|---|---|
| `--events` | kommagetrennt oder `all`: `questions`, `alarms` (ein Canary schlug an, ein Lauf verlor seinen Supervisor), `safeguards`, `limits` (ein Lauf bei 95 % seines Speicher-, Swap- oder CPU-Limits, einmal je Episode; ein Out-of-Memory-Kill; die Warnungen bei 80 und 90 % bleiben in der App, im Web und auf dem Desktop), `run-ended`, `run-failed`, `budget` (ein Lauf verbrauchte 80 % oder alles eines Budgets: [Kostengrenzen](#kostengrenzen-sandbox-ai-spend---budget)); das Nutzungslimit eines Plans oder Schlüssels (80 %, erreicht, zurückgesetzt: [llm limits](llm.md)) wird als `limits` gemeldet. Standard: Fragen und Alarme |
| `--when` | `away` (Standard) sendet nur, solange weder die Desktop-App noch die Weboberfläche die Fragen beobachtet (die Zeiten, zu denen eine Desktop-Benachrichtigung erschiene); `always` sendet unabhängig davon (die App im Tray zu Hause zählt als beobachtend). Alarme werden immer gesendet, auch in Ruhezeiten |
| `--quiet HH:MM-HH:MM` | Ortszeit; hält alles andere zurück; es wird nicht später gesendet |
| `--rate SECONDS` | keine Flut: Standard 60, `0`: kein Limit. Das erste Ereignis geht sofort; was in dieser Zeit folgt, geht als eine Nachricht ("3 questions, 1 safeguard event") |
| `--detail` | `minimal`: nur "a question is waiting on HOST" (für Dienste, denen Sie nicht mehr anvertrauen); `normal` (Standard): die Art, der Name des Laufs, ein kurzes Was ("wants a network connection") und die Zeit; `full`: auch das Ziel, der Name oder das Tool ("github.com (140.82.121.4:443)") |

- **Was eine Nachricht nie enthält:** ein Geheimnis, den Inhalt einer Datei, die Argumente eines Tool-Aufrufs oder den Pfad einer URL. Text, den eine Sandbox wählte, wird gekürzt, seine Steuer- und Markup-Zeichen unschädlich gemacht, und als einfacher Text gesendet (Telegram ohne `parse_mode`).
- Antworten vom Telefon wird nicht angeboten; mit gesetztem `notify link` trägt die Nachricht die Adresse der Weboberfläche, deren eigener Login und TOTP sie schützen.
- **Geheimnisse:** Token sind nur Geheimnis-Namen (`sandbox-ai secrets set NAME`); `~/.config/sandbox-ai/notify.json` (Modus 0600) hält nie eines, und Logs und Nachrichten zeigen nie eines. Ein Webhook im Stil von Slack oder Discord, dessen URL sein Schlüssel ist: `--webhook-secret NAME` hält die ganze URL als Geheimnis.
- **Netz:** URLs sind `https` (einfaches `http` nur zu diesem Rechner). Eine Anfrage wartet höchstens 10 Sekunden und folgt keinem Redirect (ein Token geht nie an einen anderen Host). Ein Fehler wird protokolliert (`launcher.log`, und `notify list` zeigt ihn) und hält nie einen Lauf auf.
- **ntfy:** Auf `ntfy.sh` liest jeder, der das Topic kennt, seine Nachrichten: Nehmen Sie ein langes zufälliges Topic oder einen eigenen Server mit Zugriffs-Token.
- **Telegram:** Einen Bot mit @BotFather anlegen, sein Token als Geheimnis halten, dem Bot eine Nachricht senden und die Chat-ID aus `https://api.telegram.org/botTOKEN/getUpdates` nehmen (oder @userinfobot).
- **WhatsApp** (ehrlich: der meiste Aufwand, mit Grenzen): Es braucht eine Meta-Business-App mit einer WhatsApp-Telefonnummer: ihre Phone-Number-ID, ein dauerhaftes Zugriffs-Token (eines Systembenutzers) als Geheimnis gehalten und die Nummer des Empfängers.
  - WhatsApp lässt ein Unternehmen eine Unterhaltung nur mit einer genehmigten **Nachrichtenvorlage** beginnen: Legen Sie eine an (Kategorie *utility*), deren Text eine Variable `{{1}}` hat, warten Sie auf Metas Genehmigung und geben Sie `--template NAME` (`--language` sein Code, Standard `en`); die Nachricht geht als eine Zeile in diese Variable.
  - Ohne `--template` wird ein einfacher Text gesendet, den WhatsApp nur binnen 24 Stunden zustellt, nachdem der Empfänger zuletzt an diese Nummer schrieb. Meta kann je Unterhaltung berechnen.
- **Andere Hosts:** Jeder Host sendet die Nachrichten seiner eigenen Läufe mit seinen eigenen Kanälen; App und Weboberfläche verwalten die Kanäle eines Hosts über `sandbox-ai hosts run HOST -- notify ...`.

### Kostengrenzen (sandbox-ai spend, --budget)

Der Verbindungs-Proxy zählt die Token jeder Modell-Anfrage aus ihrer Antwort (gestreamt oder nicht; Anthropics Messages-API, OpenAIs Responses und Chat Completions und die ähnlichen APIs (OpenRouter, Gemini, DeepSeek, xAI) und die `--llm`-Server): Eingabe, aus dem Cache gelesene Eingabe, in ihn geschriebene Eingabe, Ausgabe und ihr Reasoning.

- Er bepreist sie mit einer Tabelle (USD je Million Token) und schreibt eine kleine Zeile je Anfrage nach `spend-ZEIT-RUN.jsonl` im Log-Verzeichnis des Laufs (mit den anderen Logs nach `log_days` entfernt, aber nie bevor sein Monat vorbei ist: Das Limit eines Monats zählt sie). Nichts von der Unterhaltung und keine Zugangsdaten stehen darin.

```sh
sandbox-ai claude --budget 5                       # this run may cost USD 5 (or "budget" in your defaults / .sandbox-ai.json)
sandbox-ai spend                                   # by run, the costliest first; --by project|agent|provider|model|day|billing
sandbox-ai spend --by model --since 7d [--project DIR] [--run RUN] [--json]
sandbox-ai spend run NAME [--json]                 # one run: cost so far, a bar per budget, refused or raised
sandbox-ai spend raise NAME 2.50                   # a running run may spend USD 2.50 more (its refused requests go again)
sandbox-ai spend limit set --project . --day 10    # every run of this project together, per day (local time)
sandbox-ai spend limit set --all --month 200       # every run, per calendar month
sandbox-ai spend limit [--json]                    # your limits; spend limit remove --project DIR --day
sandbox-ai spend prices [--json]                   # the table: built in, with yours over it (marked *)
sandbox-ai spend prices set my-model in=0.5 out=1.5 cached=0.05 [--provider NAME]
sandbox-ai spend prices remove my-model [--provider NAME]
```

**Preise.** `sandbox/prices.json` trägt die Listenpreise der Provider (Datum und Quelle darin: `sandbox-ai spend prices`), je Million Token: `in`, `out`, `cached` (aus dem Cache gelesen), `write` (für 5 Minuten hineingeschrieben; `write_1h` für eine Stunde) und die höheren Preise eines langen Prompts, wo ein Provider sie hat. Ihre eigenen Preise liegen in `~/.config/sandbox-ai/spend.json`.

- Ein Modell wird an seinem Namen und einem Datum oder einer Version danach gefunden (`claude-sonnet-4-5-20250929`, `gpt-5-2025-08-07`), auch unter dem Namen eines anderen Providers dafür (OpenRouters `anthropic/claude-sonnet-4.5`, Bedrocks `anthropic.…-v1:0`); nie geraten.
- Ein Modell, das die Tabelle nicht nennt, hat **unbekannte** Kosten: Seine Token werden gezählt, und `spend` sagt es (`spend prices set` bepreist es, auch nachträglich).
- Bei einem Lauf mit Budget wird ein solches Modell stattdessen zu einem **Ersatzpreis** gezählt: den höchsten Ein- und Ausgabepreisen der Tabelle (jetzt USD 20 ein / USD 120 aus je Million Token), damit ein Modell ohne Preis kein Weg um ein Budget ist. Das Spend-Log, die Desktop- und Telefon-Benachrichtigung (`budget`), `spend`, `spend run`, die App und die Weboberfläche sagen, welches Modell und welcher Preis; ein später gesetzter Preis bepreist es mit diesem Preis.

**Lokal und Abo.** Ein eigener `--llm`-Server kostet 0. Ein Login zu einem Tarif (Claude Pro/Max (ein OAuth-Login), ein ChatGPT-Tarif (Codex' `chatgpt.com`)) hat keinen Preis je Token: Die Token werden gezählt, und die Kosten zeigen **Abo**; solche Anfragen hält ein Budget nie zurück.

- Codex' Runden über seinen WebSocket (die Responses-API, Codex' Standard) werden wie HTTP-Anfragen gezählt: Die Nutzung jeder Antwort wird aus den Frames gelesen, während sie vorbeigehen (der Proxy nimmt das Kompressionsangebot aus diesem Handshake). Bei einem ChatGPT-Tarif als Abo, bei einem API-Schlüssel je Token; ein aufgebrauchtes Budget beendet die Verbindung nach der Runde, die es aufbrauchte.
- "USD x + Abo" heißt, einige Anfragen des Laufs wurden wirklich je Token bezahlt.
- Die Statistik (App, Web, `sandbox-ai logs`) zählt die Arten von Token - Eingabe nicht aus dem Cache, aus dem Cache gelesen, in ihn geschrieben (davon für 1 Stunde), Ausgabe (davon Denken) -, dieselben Zahlen wie `spend`; ihre Tabelle der Modellkosten zeigt die Token jedes Modells neben seinen Kosten. Unter einem Cent haben die Kosten überall vier Stellen (`USD 0.0067`).

**Budgets.** `--budget USD` für einen Start (`-bu`; auch `"budget"` in `defaults.json` (`sandbox-ai defaults set budget 5`) oder in der `.sandbox-ai.json` des Projekts; die Kommandozeile gewinnt gegen die Projektdatei, die Projektdatei gegen Ihre Standardwerte) und Limits je Tag oder Monat für ein Projekt oder für alles (`spend limit set`). Das Limit eines Tages oder Monats zählt, was jeder Lauf darin ausgab: die Läufe vor diesem bei seinem Start, die neben ihm laufenden binnen etwa einer halben Minute (der Launcher sagt es dem Proxy).

**80 % und 100 %**

- Bei 80 % eines Budgets werden Sie informiert: eine Desktop-Benachrichtigung und die Telefonkanäle, die das Ereignis `budget` nehmen ([Telefon-Benachrichtigungen](#benachrichtigungen-aufs-telefon-sandbox-ai-notify)).
- Bei 100 % lehnt der Proxy die **nächste** Modell-Anfrage des Laufs an einen Provider mit einem `sandbox-ai:`-Fehler in der eigenen Form der API ab, den der Agent zeigt (HTTP 402; OpenAIs `insufficient_quota`, das die Clients nicht wiederholen). Eine laufende Anfrage wird nie abgeschnitten: Die Prüfung geschieht vor einer Anfrage. Ist ein Budget aufgebraucht, wird auch jede andere Anfrage mit Body an einen solchen Provider (seine Batches, Embeddings, ein WebSocket) zurückgehalten.
- `spend raise RUN USD` oder **Budget erhöhen…** im Systemmonitor der App und der Weboberfläche lässt den Lauf weitermachen; Erhöhungen addieren sich. Nur Sie können erhöhen: Der Control-Socket lehnt einen Prozess der Sandbox ab.

**Wo man es sieht:** `sandbox-ai spend`, `sandbox-ai stats usage` (ein Abschnitt je Projekt, Lauf oder Agent), `sandbox-ai report` (Modellkosten), der Systemmonitor der App (eine Spalte Kosten, die bisherigen Kosten des gewählten Laufs mit einem Balken je Budget) und der der Weboberfläche.

**Was er nicht sehen kann:** Verkehr, den der Proxy nicht öffnet (`--no-inspect`, `--no-proxy`); was andere Endpunkte eines Providers kosten (Batches, Embeddings, Bilder, eine Modell-API über einen WebSocket: nicht bepreist, nur zurückgehalten, sobald ein Budget aufgebraucht ist); eigene Rabatte und Steuern eines Providers. Die Rechnung ist die des Providers. Ein `--budget` mit `--no-proxy` wird abgelehnt: Nichts würde es halten.

**Gestreamte Chat Completions.** OpenAIs API (und die ähnlichen) nennt die Nutzung einer gestreamten Antwort nur, wenn die Anfrage danach fragt (`stream_options.include_usage`).

- Bei einem Lauf mit Budget fügt der Proxy jeder gestreamten Chat-Completions-Anfrage ohne es `"stream_options": {"include_usage": true}` hinzu (sonst ändert sich nichts am Body; das Verbindungs-Log markiert es `spend_include_usage`); der Agent bekommt dann auch das letzte Ereignis des Streams mit der Nutzung und ohne Choices.
- Ohne Budget geht die Anfrage genau so, wie der Agent sie sandte. Ein Anfrage-Body, den der Proxy nicht lesen kann (komprimiert, größer als 32 MiB), geht, wie er kam.

## Regelwerke

Die Netzwerkoptionen entscheiden, welche Hosts der Agent erreicht. Regelwerke entscheiden, was er dort tun darf und welche MCP-Tools er aufrufen darf. Sie **erlauben, fragen oder verweigern** jede HTTP-Anfrage (nach Host, Methode, Pfad, Query, Headern und JSON- oder Formular-Body), jeden MCP-Tool-Aufruf (nach Tool und Argumenten) und jedes Gerät, das der Agent bekommt (nach USB-IDs, Seriennummer, Klasse, Subsystem und Pfad). Das Vorbild sind Progents Privilegienregeln für Tool-Aufrufe.

- Die Regeln werden außerhalb des Agenten durchgesetzt: durch den Verbindungs-Proxy und das Relay vor jedem MCP-Server (zwei Prozesse, die der Agent weder erreichen noch ändern kann) und bei Geräten durch den Launcher auf dem Host.
- Regeln für die eigenen Tools des Agenten (Bash, Dateibearbeitungen, WebFetch) laufen über seine Hooks: eine Leitplanke, keine Grenze (siehe *Die eigenen Tools des Agenten* unten).

Regelwerke kommen aus fünf Quellen. Jedes ist eine JSON-Datei desselben Formats:

| Regelwerk | Gesteuert von |
|---|---|
| `/etc/sandbox-ai/policy.json`, Schlüssel `"rules"` | dem Administrator |
| `~/.config/sandbox-ai/rules.json` (falls vorhanden) | Ihnen, bei jedem Start |
| `--rules FILE` (wiederholbar; außerhalb jedes Workspace) | Ihnen, für diesen Start |
| `--allow-http 'HOST METHODS PATH'` | Ihnen, wie bisher |
| die vertraute Projektdatei, Schlüssel `"rules"` | dem Projekt |

**Jedes Regelwerk entscheidet für sich, und die strengste Entscheidung gewinnt** (deny vor ask vor allow). Kein Regelwerk kann erweitern, was ein anderes einengt: Das `allow` eines Projekts überstimmt nie Ihr `deny`, und Ihr `allow` beantwortet nie das `ask` des Administrators. Auch keine Regel öffnet die Firewall: Eine Anfrage, die eine Regel erlaubt, muss trotzdem eine sein, die die Netzwerkoptionen durchlassen.

`--allow-github` öffnet `api.github.com` für jede Anfrage, der Agent könnte also auch Gists oder Issues anlegen. Diese Datei hält sie draußen und lässt den Rest der API arbeiten:

```json
{
  "version": 1,
  "http": [
    {"id": "no-gists", "host": "api.github.com", "path": "/gists/**", "decision": "deny",
     "reason": "gists can publish workspace data"},
    {"id": "no-issue-writes", "host": "api.github.com", "methods": ["POST", "PATCH", "PUT", "DELETE"],
     "path": "/repos/*/*/issues/**", "decision": "deny"},
    {"id": "releases", "host": "api.github.com", "methods": "POST", "path": "/repos/*/*/releases",
     "decision": "ask"}
  ],
  "mcp": [
    {"id": "reads", "server": "files", "tool": ["read_file", "list_directory"], "decision": "allow"},
    {"id": "writes", "server": "files", "tool": "write_file",
     "args": {"path": {"path_glob": "/work/src/**"}}, "decision": "allow"},
    {"id": "deletes", "server": "files", "tool": "delete_file", "decision": "ask"},
    {"id": "rest", "server": "files", "tool": "*", "decision": "deny", "priority": 1000}
  ]
}
```

```bash
sandbox-ai claude --allow-github --rules ~/.config/sandbox-ai/github.json --mcp files
sandbox-ai claude --rules ~/.config/sandbox-ai/github.json --dry-run   # check a file: lists the rulesets, stops on errors
```

**`sandbox-ai rules`**

- `rules check [FILE ...] [--json]` prüft Regelwerk-Dateien, wie `--rules` sie liest; ohne FILE Ihre (`rules.json`), die Richtlinie des Administrators und die Projektdatei hier (oder `--project DIR`; eine noch nicht vertraute wird so genannt). Es endet mit 1, wenn eine kaputt ist.
- `rules show [--agent AGENT] [--project DIR] [--json] [-- OPTIONS]` listet die Regelwerke, die ein Start von AGENT hier mit OPTIONS hätte, in ihrer Reihenfolge, je mit Herkunft (die Richtliniendatei, der Sicherheitsmodus, Ihre Datei, eine `--rules`-Datei, `--allow-http`, die Projektdatei, `--publish`, `--telemetry`) und ihren Regeln. `rules show NAME` zeigt die HTTP-Regeln, die der laufende Start NAME jetzt hält.
- `rules receive [--json] < RULESET` hält das Regelwerk auf der Standardeingabe (geprüft) als `~/.config/sandbox-ai/received-rules/SHA256.json` fest und gibt seinen Pfad für `--rules` aus: Das Board der App kopiert das eigene Regelwerk eines Projekts so auf einen anderen Host, über die SSH-Verbindung, die es hat, für einen Board-Start dort (der `--no-config` übergibt), und `session copy` tut dasselbe für eine Sitzung, deren Projektdatei eines hat.
- `rules reload NAME` lässt einen laufenden Start seine HTTP-Regeln neu lesen: Ihre `rules.json`, seine `--rules`-Dateien und die `"rules"` seiner Projektdatei, wie sie jetzt sind (eine Projektdatei, die sich seit dem Vertrauen änderte, wird abgelehnt: Vertrauen Sie ihr erneut).
  - Die eigenen Regelwerke des Starts bleiben, wie sie waren: die Richtlinie des Administrators (eine seither geänderte Richtlinie kommt als `policy (now)` hinzu: Sie kann nur einengen), die des Sicherheitsmodus, `--publish`, `--telemetry` und `--allow-http`; da die strengste Entscheidung gewinnt, kommt kein Reload daran vorbei.
  - Der Supervisor prüft und kompiliert die neuen Regeln, bevor der Proxy sie nimmt (binnen einer Sekunde); eine kaputte Datei, ein Host, den der Proxy nicht öffnet (`--no-inspect`), oder von der Richtlinie verbotene `--rules` lehnen den Reload ab, und die Regeln bleiben.
  - MCP-, Tool- und Geräteregeln werden nur bei einem Start gelesen: Der Reload nennt die Regelwerke, deren solche Regeln auf den nächsten Start warten. Ein Start einer älteren Version (oder mit `--no-proxy`) lässt sich nicht neu laden.

**Das Format.** Ein Regelwerk hat `"version": 1`, optional `"description"`, `"defaults"`, die Listen `"http"`, `"mcp"`, `"devices"` und `"tool"`, `"untrusted"` (Quellen nicht vertrauenswürdigen Inhalts, siehe *der Taint des Laufs* unten) und `"canary"` (was auf das Lesen einer [Köderdatei](security.md#köderdateien-canaries) und ein hinausgehendes Canary-Token folgt).

- Jede Regel hat eine `id` (bis zu 64 Buchstaben, Ziffern, `.`, `_`, `:` oder `-`; sie nennt die Regel in Logs und Fragen) und eine `decision`: `allow`, `ask` oder `deny`.
- Eine Regel kann auch eine `priority` (Standard 100, niedriger kommt zuerst), einen `reason` (eine Zeile, dem Agenten und in der Frage gezeigt) und eine `description` haben.

| HTTP-Regel | Bedeutung |
|---|---|
| `host` (nötig) | Ein Name, `*.DOMAIN` (die Namen unterhalb von DOMAIN), eine Adresse oder `*` für jeden Host; ein String oder eine Liste |
| `methods` | `GET`, `["POST", "PUT"]` oder `*` (der Standard) |
| `path` | Ein Muster oder eine Liste (Standard `/**`): `*` trifft innerhalb eines Segments, `**` über Segmente; `/gists/**` deckt auch `/gists` |
| `query`, `headers` | `{"NAME": condition}` für Query-Parameter und Header (Header-Namen in beliebiger Schreibung) |
| `body` | Eine Bedingung an den Body: JSON (gleich welchen deklarierten Typs) oder ein Formular mit `application/x-www-form-urlencoded` |

| MCP-Regel | Bedeutung |
|---|---|
| `server` | Der Name des MCP-Servers (wie in `--mcp NAME`), eine Liste oder `*` (der Standard) |
| `tool` (nötig) | Ein Tool-Name oder ein Muster mit `*`, oder eine Liste |
| `args` | `{"NAME": condition}` für die Argumente des Aufrufs |

| Geräteregel | Bedeutung |
|---|---|
| `usb` | `VENDOR:PRODUCT` in Hex (`2e8a:000a`) oder `VENDOR:*`; ein String oder eine Liste |
| `serial` | Die USB-Seriennummer, `*` als Wildcard; ein String oder eine Liste |
| `class` | Eine USB-Klasse des Geräts oder einer seiner Schnittstellen: `hid`, `cdc`, `cdc-data`, `video`, `audio`, `mass-storage`, `smart-card`, `wireless`, `printer`, `hub`, `misc`, `vendor` und die anderen der USB-Spezifikation, oder zwei Hex-Ziffern |
| `subsystem` | Das Kernel-Subsystem des Knotens: `tty`, `usb` (rohes USB), `video4linux`, `sound`, `drm`, `misc` und so weiter |
| `node` | Ein Pfadmuster unter `/dev` (`*` innerhalb eines Segments, `**` über Segmente), verglichen mit dem Knoten, dem angegebenen Pfad und den Links, die udev dazu machte (`/dev/serial/by-id/...`); `cdi:nvidia.com/gpu=all` für `--gpu nvidia` mit Podman |

Eine Geräteregel braucht mindestens eines davon, und jedes angegebene muss passen. Geräteregeln beurteilen `--device`, `--gpu` (`/dev/dri` als ein Knoten), `sandbox-ai devices add` und jedes erneute Einstecken. Dieses Regelwerk lässt den Agenten ein Board und `/dev/kvm` haben, fragt vor rohem USB zum Board und lehnt alles andere ab:

```json
{
  "version": 1,
  "defaults": {"devices": "deny"},
  "devices": [
    {"id": "pico", "usb": "2e8a:000a", "decision": "allow"},
    {"id": "pico-raw", "usb": "2e8a:000a", "subsystem": "usb", "decision": "ask", "priority": 50,
     "reason": "raw USB to the Pico (picotool, flashing)"},
    {"id": "kvm", "node": "/dev/kvm", "decision": "allow"},
    {"id": "no-cameras", "class": "video", "decision": "deny", "priority": 10}
  ]
}
```

**Welche Regel entscheidet.** Innerhalb eines Regelwerks werden die Regeln mit der niedrigsten `priority`-Zahl zuerst versucht, bei gleicher Priorität `deny` vor `ask` vor `allow`, dann in Dateireihenfolge. Die erste passende Regel entscheidet. Passt keine, gilt in dieser Reihenfolge:

- **Allow-Listen.** Sobald ein Host in einem Regelwerk eine `allow`-Regel hat (`*` zählt nicht), lehnt dieses Regelwerk jede andere Anfrage an den Host ab, wie `--allow-http` es immer tat. Ebenso, sobald ein Tool eine `allow`-Regel hat, lehnt das Regelwerk jeden anderen Aufruf dieses Tools ab, und sobald ein Vendor:Product eine `allow`-Regel hat, jedes andere Gerät davon (eine andere Seriennummer, eine andere Klasse). Um einen ganzen Server auf seine erlaubten Tools zu begrenzen, fügen Sie ein `deny` für sein Tool `*` mit hoher Prioritätszahl hinzu, wie oben.
- **Standards.** Sonst gelten die `"defaults"` des Regelwerks: `{"http": "ask"}`, `{"mcp": "deny"}`, `{"devices": "deny"}` oder `{"tool": "ask"}`. Ist keiner gesetzt, hat das Regelwerk nichts zu sagen, und andere Regelwerke entscheiden; ohne Regel irgendwo wird die Anfrage oder der Aufruf erlaubt.

**Bedingungen** sind eine Teilmenge von JSON Schema: `type`, `const`, `enum`, `pattern`, `minLength`, `maxLength`, `minimum`, `maximum`, `items`, `properties`, `required`, `additionalProperties: false`, `not`, `anyOf` und `allOf`. sandbox-ai ergänzt `glob` (`*` steht für beliebige Zeichen), `path_glob` (absolute Pfade, nach Auflösen von `.`, `..` und doppelten Schrägstrichen verglichen; `*` und `**` wirken wie in `path`) und `optional`. Drei Regeln weichen von JSON Schema ab, damit eine Regel sich nicht umgehen lässt:

- Ein `pattern` muss den ganzen Wert treffen, nicht nur seinen Anfang. `.` trifft einen Zeilenumbruch nur, wo beide Lesarten übereinstimmen: Schreiben Sie `(?s)`, wenn es soll.
- Ein Name unter `args`, `query`, `headers` oder `properties` muss vorhanden sein. Ein weggelassenes Argument scheitert an seiner Bedingung und überspringt die Regel nie. Schreiben Sie `"optional": true`, wenn es fehlen darf; bei einer `deny`-Regel verweigert das auch den Aufruf, der es weglässt.
- Ein Schlüsselwort für einen anderen Typ als den des Werts (ein `pattern` auf eine Liste) macht das Ergebnis unbekannt, statt zu bestehen.

**Was Server anders lesen könnten, ist unbekannt.** Das umfasst:

- einen doppelt oder auch in anderer Schreibung gegebenen JSON-Schlüssel;
- einen Body, der sich nicht parsen lässt (kein JSON oder Formular, anders als mit gzip oder deflate komprimiert, größer als 1 MiB);
- eine Query mit `;` oder einem wiederholten Namen;
- eine Methoden-Überschreibung (`X-HTTP-Method-Override`, `X-HTTP-Method`, `X-Method-Override`, `_method`) oder Pfad-Überschreibung (`X-Original-URL`, `X-Rewrite-URL`);
- einen Pfad, der nur bei ignorierter Groß-/Kleinschreibung oder nur ohne NUL oder nachgestellte Punkte passt, einen relativen Pfad unter `path_glob` und einen Wert länger als 100.000 Zeichen unter `pattern`.

Eine `allow`-Regel braucht einen eindeutigen Treffer, während `deny`- und `ask`-Regeln auch einen unbekannten nehmen: Was sich nicht beurteilen lässt, wird nie von einer Regel erlaubt. Bei einem Gerät ist unbekannt, was sich nicht aus sysfs lesen lässt: ein Knoten, den sysfs nicht kennt, ein Link, der aus `/sys/devices` hinausführt, ein Attribut, das keine reguläre Datei ist, eine Seriennummer, die kein druckbares ASCII ist.

**Im Proxy.** HTTP-Regeln gelten für jeden Namen, den eine Anfrage erreichen könnte, wie `--allow-http`-Regeln: den geprüften Servernamen, den `Host`-Header und die festgeschriebenen Adressen des Hosts, eine nackte IP ist also kein Weg daran vorbei. Pfade werden verglichen, wie Server sie auflösen.

- Eine Anfrage, die eine Regel verweigert, bekommt ein `403` mit dem Grund, den der Agent lesen kann.
- Ein `ask` hält die Anfrage für eine Frage (Art `http`: Methode, URL, Regel und der Anfang des Bodys, geschwärzt); *Immer erlauben* gilt nur für den Lauf. Mit `--ask off` wird die Anfrage abgelehnt.
- Könnte eine Body-Bedingung entscheiden, wird der Body (bis 1 MiB) gelesen, bevor etwas den Server erreicht.
- Sobald ein Regelwerk HTTP-Regeln hat, trägt jeder Eintrag `http` und `denied` im Verbindungs-Log `decision`, `rule` und `ruleset`. Das Feld `rule` hält die `id` der Regel; `(unlisted)` für eine Anfrage außerhalb der Allow-Regeln eines Hosts; `(default)`; `(host)` für einen anderen `Host`-Header als den geprüften Namen; oder `null`, wenn kein Regelwerk etwas zu sagen hatte.
- HTTP-Regeln brauchen den Proxy, und ein Host unter `--no-inspect` kann keine haben: Ein solcher Start wird abgelehnt.

**Im MCP-Relay (dem Gateway).** Das Relay prüft jedes `tools/call`, bevor der Server es sieht. Es beantwortet einen verweigerten Aufruf selbst, mit einem Fehlerergebnis, das den Grund nennt, und `tools/list` lässt die Tools weg, deren jeder Aufruf verweigert würde.

- Jede andere Anfrage, die den Server handeln lässt, wird genauso beurteilt, unter dem Namen ihrer Methode, wo der eines Tools stünde: `resources/read`, `resources/subscribe`, `prompts/get`, `completion/complete` und jede Methode, die ein späteres Protokoll hinzufügt (`{"server": "files", "tool": "resources/read", "args": {"uri": {"glob": "file:///work/docs/*"}}, "decision": "allow"}`; `"tool": "resources/*"` für alle). Ein Regelwerk, dessen Standard für `mcp` `deny` oder `ask` ist, gilt daher auch für die Ressourcen und Prompts eines Servers: Erlauben Sie die gewünschten mit Namen.
- Nur was den Server beschreibt, passiert unbeurteilt: sein Handshake, `ping`, sein Log-Level, seine Listen (`*/list`) und Benachrichtigungen.
- Das Relay lehnt JSON-RPC-Batches ab, Zeilen, die nicht genau eine JSON-Nachricht sind, doppelt gegebene Schlüssel, Methodennamen in anderer Schreibung und Tool-Namen mit anderen Zeichen als `A-Z a-z 0-9 _ - . : /`. Nachrichten werden neu kodiert weitergegeben, der Server parst also, was geprüft wurde.
- Jeder Aufruf wird nach `~/.local/state/sandbox-ai/mcp/NAME/mcp-calls.jsonl` geschrieben, mit seinen Argumenten (gekürzt und geschwärzt), Entscheidung, Regel, Regelwerk und Antwort, dann seinem Ergebnis (Größe, `is_error`, Dauer).
- Eine Frage zu einem Aufruf erscheint in `sandbox-ai approvals` (Lauf `mcp-NAME`) und als Desktop-Benachrichtigung; bei einem MCP-Server heißt `run`: bis der Server stoppt.
- Die Regeln eines Servers gehören zu dem, was er ist: Ein Agent mit anderen Regeln für einen laufenden Server wird abgelehnt, bis `sandbox-ai mcp stop NAME`.

**Was ein Server von der Seite des Agenten verlangt.** Ein MCP-Server kann den Agenten bitten:

- Ihnen ein Formular zu zeigen oder eine Webseite zu öffnen (`elicitation/create`, sein URL-Modus seit MCP 2025-11-25);
- Ihr Modell einen Prompt des Servers beantworten zu lassen (`sampling/createMessage`, mit den Tools des Servers und, mit `includeContext`, dem Kontext des Agenten);
- die Ordner des Agenten zu listen (`roots/list`);
- mit der Datei-Erweiterung, die Claude Code umsetzt, eine Ihrer Dateien an eine vom Server gewählte URL hochzuladen (`upload_required`).

Bis MCP 2025-11-25 sind das Anfragen auf dem Stream des Servers; ab 2026-07-28 kommen sie innerhalb eines Ergebnisses (`resultType: "input_required"`), das der Agent beantwortet, indem er seinen Aufruf wiederholt. Das Relay beurteilt jede davon, auf welchem Weg auch immer sie kommt, nach den `mcp`-Regeln des Servers unter dem Namen der Methode (`files/upload` für einen Upload); nur Regeln, deren `tool` eine solche Methode nennt, zählen (sie hat ein `/`: `elicitation/create`, `sampling/*`; eine Regel für `"*"`, jedes Tool, tut es nicht):

```json
{"version": 1, "mcp": [
  {"id": "forms", "server": "github", "tool": "elicitation/create", "args": {"mode": {"const": "form"}}, "decision": "allow"},
  {"id": "no-sampling", "server": "*", "tool": "sampling/*", "decision": "deny"}
]}
```

- Wo keine solche Regel entscheidet, **werden Sie gefragt** (Art `mcp`, die Methode als Tool, mit dem, was der Server will: der Host der Seite, die Felder des Formulars, die Zahl der Nachrichten und ob der Kontext des Agenten mitgeht, die Hosts des Uploads); ein Regelwerk, dessen `mcp`-Standard `deny` ist, verweigert.
- `roots/list` ist die Ausnahme: Es gibt nur die Ordnernamen des Agenten an einen Server in einer eigenen Sandbox, also kommt es ohne Frage durch, wo keine Regel es nennt, und wird aufgezeichnet. In den Modi `high` und `paranoid` wird es wie oben gefragt, ebenso für einen Server außerhalb einer eigenen Sandbox (einen, der an seinem Endpunkt auf diesem Rechner oder in Ihrem Netz erreicht wird, etwa der von Burp oder x64dbg).
- Abgelehnt sieht es der Agent nie: Das Relay lehnt eine Elicitation ab und beantwortet alles andere mit einem Fehler an den Server, und ein Ergebnis, das Eingabe verlangte, wird zum Fehler des Aufrufs.
- Der Wiederholungsversuch eines erlaubten Aufrufs mit der Eingabe, die sein Server verlangte, wird nicht erneut gefragt. Pings und die Buchführung von Tasks passieren.
- *Für diesen Lauf erlauben* deckt denselben Server, dieselbe Art und denselben Host, bis der Lauf endet.
- *Immer erlauben* merkt sich genau diesen Server und diese Art für das Projekt (`mcp:SERVER:METHOD`; eine URL-Elicitation oder ein Upload auch mit dem einen Host seiner URL, `mcp:SERVER:METHOD@HOST`, nie alle Hosts; Sampling und Roots nur die Art), wohin jede "immer"-Antwort geht (`approved.json`). Seine späteren Starts lassen diese Anfrage ohne Frage durch, außer eine Regel verweigert oder fragt. Eine URL, die Parser verschieden lesen (ein Benutzerteil, ein Backslash, Leerzeichen), oder ein Upload an mehrere Hosts lässt sich so nicht benennen und wird höchstens für den Lauf erlaubt.
- Gelistet und vergessen wie die anderen gemerkten Antworten: Freigaben > Inspektion > Gemerkt in der App (Vergessen…), Gemerkte Antworten in der Weboberfläche, und

```bash
sandbox-ai approvals remembered
sandbox-ai approvals forget ~/src/app mcp:bank:elicitation/create@login.example
```

- Das Relay des Laufs beurteilt diese Anfragen, und nur es (es kennt das Projekt des Laufs und fragt über den Lauf); das eigene Gateway des Servers reicht sie weiter (festgehalten mit `decision: pass`). `sandbox-ai report` zählt sie je Server (gefragt, nicht erlaubt, immer erlaubt, ihre Arten).
- Einträge in `mcp-calls.jsonl`: Ereignis `server-request` (Methode, wie sie kam: `request`, `input_required`, `task`, `url_elicitation`, `upload_required`; Entscheidung) und `server-answer` (die Antwort des Agenten: ihre Größe, die `action` einer Elicitation, nie was Sie tippten).
- **Nicht weitergereicht** (Ereignis `dropped`; das Relay des Laufs verwirft sie und taintet den Lauf für die dann offenen Aufrufe): eine Zeile des Servers, die das Relay nicht als eine JSON-Nachricht lesen kann, die aber wie JSON aussieht, ein doppelt gegebener Schlüssel in einer Nachricht mit Methode und ein Batch mit einer Anfrage darin. Ist genau eine Anfrage offen, wird sie sofort mit diesem Grund beantwortet; bei mehreren keine (ihre Antworten können noch kommen), und eine, die der Server offen lässt, bekommt diesen Grund, wenn der Server endet. `sandbox-ai report` zählt solche Zeilen.

**MCP-Revisionen.** Das Relay reicht die Version weiter, die jede Seite nennt; es liest MCP bis 2025-11-25 (ein Handshake) und 2026-07-28 (zustandslos: die Version im `_meta` jeder Anfrage, `server/discover` statt `initialize`).

- `server/discover` passiert wie `initialize`, und die leeren Fähigkeiten seiner Antwort werden herausgenommen wie die des Handshakes.
- Beantwortet ein Server die Discover-Probe eines Clients, der beides spricht (Claude Codes SDK, das Python-SDK 2.x), mit einem Fehler der alten Zeit oder endet daran, beantwortet das Relay diese Probe für den Rest des Laufs selbst, damit ein Server, der bei unbekannten Anfragen endet, nicht erneut getötet wird.
- Das Ergebnis eines Tasks taintet den Lauf wie das Ergebnis des Tools, dessen Aufruf ihn machte; die `tasks/*`-Anfragen zu einem solchen Task passieren, andere werden wie zuvor beurteilt.
- Die eigenen Server von sandbox-ai (das Demo, ein Helfer, das Board eines Teams, eine Brücke) sprechen beide Zeiten; `sandbox-ai mcp check` und der Build-Smoke bieten 2025-11-25 an, und der Smoke sagt, welche Version der Server beantwortete. Einzelheiten: `docs/design/mcp-protocol-2026.md`.

**Nicht vertrauenswürdiger Inhalt: der Taint des Laufs.** Ein Regelwerk kann Quellen nicht vertrauenswürdigen Inhalts (Antworten von Hosts, Ergebnisse von MCP-Tools) unter `"untrusted"` markieren. Eine Regel mit `"when": {"tainted": true}` gilt erst, wenn solcher Inhalt in den Lauf kam:

```json
{
  "version": 1,
  "untrusted": [
    {"id": "web", "host": "*"},
    {"id": "fetch", "server": "fetch", "tool": "*"}
  ],
  "http": [
    {"id": "tainted-writes", "host": "*", "methods": ["POST", "PUT", "PATCH", "DELETE"],
     "when": {"tainted": true}, "decision": "ask"}
  ],
  "mcp": [
    {"id": "tainted-files", "server": "files", "tool": ["write_file", "move_file"],
     "when": {"tainted": true}, "decision": "ask"}
  ]
}
```

Das ist CaMeLs Regel auf der Ebene von sandbox-ai. sandbox-ai kann nicht sehen, wie Daten im Modell fließen; ist nicht vertrauenswürdiger Inhalt im Kontext des Agenten, kann jede spätere Aktion darin versteckten Anweisungen folgen. Mit der obigen Datei fragt jeder Schreibzugriff an einen anderen Host als den eigenen Provider des Agenten zuerst, ebenso jeder Push (ein Push ist ein POST) und die gewählten MCP-Tools.

- **Der Taint kommt zuerst.** Der Proxy hält den Kopf einer Antwort von einem solchen Host, bis der Supervisor den Taint festgehalten hat, und das MCP-Relay hält ihn fest, bevor es das Ergebnis eines Tools weitergibt. Die nächste Anfrage des Agenten trifft schon die Regeln für getaintete Läufe.
- **Quellen** nehmen `"host"` (und optional `"path"`) für Antworten von Hosts oder `"tool"` (und optional `"server"`) für Ergebnisse von MCP-Tools oder `"agent"` und `"tool"` für die eigenen Tools des Agenten (seine Hooks, siehe unten). `"host": "*"` markiert jeden Host außer dem Provider. Inhalt, der kein HTTP ist oder ungeöffnet passiert (`--no-inspect`), zählt allein nach seinem Host.
- **Der eigene Provider des Agenten** (seine Modell-API- und Login-Hosts, die von `--frontier`, der `--llm`-Server) ist nie eine Quelle und wird nie gehalten. Das gilt nur unter seinem geprüften Namen: Der Name des Providers in einem `Host`-Header, der an einen anderen Server geht, zählt nichts.
- **Sichtbar:** Eine Frage, die eine solche Regel hält, sagt warum ("asked because untrusted content from news.example entered this run at 10:00:00Z"). Das Verbindungs-Log bekommt ein Ereignis `taint`, und jeder spätere Eintrag trägt `tainted`; die MCP-Aufrufe des Laufs tragen es in `mcp-calls.jsonl` im Log-Verzeichnis. `sandbox-ai activity` zeigt das Ereignis, und `sandbox-ai net show` zeigt, seit wann der Lauf getaintet ist und woher.
- **Nur Sie nehmen ihn zurück:** `sandbox-ai net untaint [RUN]`. Ein neuer Lauf startet ungetaintet.
- **MCP-Server je Lauf:** Der Agent erreicht jeden MCP-Server über ein Relay des Supervisors seiner eigenen Sandbox. Das Relay wendet diese Regeln an, stellt ihre Fragen den Freigaben dieses Laufs und protokolliert die Aufrufe dieses Laufs. Die eigenen Sockets der Server sind vor dem Agenten verborgen.

Grenzen:

- Der Taint ist absichtlich grob: Jeder spätere Schreibzugriff fragt, wie unzusammenhängend er mit dem Inhalt auch ist.
- Inhalt, der in eine Datei geschrieben und in einem neuen Lauf gelesen wird, wird dort nicht gesehen.
- Anfragen, die beim Festhalten des Taints schon auf anderen Verbindungen unterwegs sind, werden nicht gehalten.
- Nur Inhalt von Hosts und Tools, die ein Regelwerk markiert, wird verfolgt.

**Die eigenen Tools des Agenten: seine Hooks.** Regeln unter `"tool"` gelten für die eigenen Tools des Agenten, bevor sie laufen: Bash, Dateibearbeitungen, WebFetch und dergleichen.

```json
{
  "version": 1,
  "untrusted": [{"id": "search", "agent": "*", "tool": ["WebSearch", "WebFetch"]}],
  "tool": [
    {"id": "downloads", "tool": "Bash", "args": {"command": {"pattern": "(?s).*\\b(curl|wget)\\b.*"}},
     "decision": "ask"},
    {"id": "edits-in-work", "tool": ["Write", "Edit", "MultiEdit", "apply_patch"],
     "args": {"paths": {"not": {"items": {"path_glob": ["/work/**", "/tmp/**"]}}}}, "decision": "deny"},
    {"id": "docs", "tool": "WebFetch", "args": {"url": {"glob": "https://docs.python.org/*"}},
     "decision": "allow"},
    {"id": "tainted-bash", "tool": "Bash", "when": {"tainted": true}, "decision": "ask"}
  ]
}
```

| Tool-Regel | Bedeutung |
|---|---|
| `agent` | `claude`, `codex`, `opencode`, `opencode2`, `qwen`, `hermes`, `pi`, `dsh`, `letta`, `goose`, eine Liste oder `*` (der Standard) |
| `tool` (nötig) | Ein Tool-Name oder ein Muster mit `*`, oder eine Liste |
| `args` | `{"NAME": condition}` für die Eingabe des Tools |

`"defaults": {"tool": "ask"}` lässt jeden anderen Tool-Aufruf fragen. Die Allow-Listen-Regel und `when` wirken wie bei MCP-Tools.

- **Tool-Namen** sind die von Claude Code: `Bash`, `Read`, `Write`, `Edit`, `MultiEdit`, `Glob`, `Grep`, `LS`, `WebFetch`, `WebSearch`, `Task` und `mcp__SERVER__TOOL` für MCP-Tools. Codex nennt seine Shell `Bash` und seine Dateibearbeitungen `apply_patch`. Die Namen von OpenCode werden auf diese abgebildet (`bash` auf `Bash`, `write` auf `Write`, `webfetch` auf `WebFetch`, `patch` auf `apply_patch`, das Argument `filePath` auf `file_path`).
- **Die Namen der neueren Agenten** werden ebenfalls abgebildet, je aus ihrem geprüften Release:

| Agent | Tool-Namen |
|---|---|
| Qwen Code | `run_shell_command`, `write_file`, `web_fetch` |
| Hermes | `terminal`, `write_file`, `patch` (in seinem Patch-Modus `apply_patch`), `web_extract` |
| Pi, DSH | `bash`, `write`, `edit` |
| oh-my-pi | `bash`, `write`, `edit`, `web_search` |
| OpenCode 2 | `shell`, `write`, `patch` |
| Goose | `developer__shell`, `developer__write`, `developer__edit` |
| Letta Code | benennt seine Tools wie Claude Code |

- Ihr `path` wird zu `file_path`, OpenCode 2s `oldString` zu `old_string`, Gooses `before` und `after` zu `old_string` und `new_string`. Eine Regel gilt für jeden Agenten; `"agent"` begrenzt sie auf einige. Ein Aufruf, der ein Argument unter beiden Namen mit zwei Werten gibt (Pis `path` und daneben ein `file_path`), wird abgelehnt: Das Tool des Agenten nähme sein eigenes, die Regeln das andere.
- **Argumente** sind die Eingabe des Tools, wie der Agent sie sendet: `command` bei Bash, `file_path` bei Read, Write und Edit, `url` bei WebFetch. sandbox-ai ergänzt `paths`, die Dateien, die ein Aufruf nennt, absolut gemacht gegen das Arbeitsverzeichnis des Agenten: `file_path`, `notebook_path` oder `path`; jede Datei eines Codex-Patches; das Arbeitsverzeichnis einer Suche ohne `path`. Der Agent kann `paths` nicht selbst setzen. Ein String länger als 256 KiB ist für die Regeln unbekannt; er wird nie gekürzt.
- **Nicht vertrauenswürdige Tools.** Eine Quelle mit `"agent"` und `"tool"` markiert die Ergebnisse des eigenen Tools des Agenten als nicht vertrauenswürdig. Das zählt bei `WebSearch`: Claude Code führt es bei Anthropic aus, der Proxy sieht es also nie. Der Lauf wird getaintet, sobald ein solcher Aufruf erlaubt wird, bevor sein Ergebnis eintrifft.
- **Wie sie installiert werden.** Der Launcher schreibt die Hooks als verwaltete Konfiguration des Agenten und mountet sie schreibgeschützt:

| Agent | Wo und wie |
|---|---|
| Claude Code | `/etc/claude-code/managed-settings.json` mit `allowManagedHooksOnly`. Nur diese Hooks laufen, und das eigene `disableAllHooks` des Agenten schaltet sie nicht ab |
| Codex | `/etc/codex/requirements.toml` mit `allow_managed_hooks_only = true` und dem angehefteten Feature `hooks`. Eine Konfiguration, die das Feature abschaltet, lässt Codex nicht starten. Ein Codex älter als 0.131.0 ignorierte diese Schlüssel wortlos, der Start wird also abgelehnt (der Supervisor führt `codex --version` aus) |
| OpenCode | ein Plugin (`tool.execute.before` und `after`), genannt in `OPENCODE_CONFIG_CONTENT` |
| Qwen Code | seine Systemeinstellungen `/etc/qwen-code/settings.json`, die über denen des Benutzers und des Projekts gewinnen. Die Hooks sind `sequential`, Qwen Code führt also die des Projekts und des Benutzers zuerst aus, und die Regeln prüfen die Eingabe, die sie umschrieben; `disableAllHooks` ist auf aus angeheftet, und `--bare` und `--safe-mode` (gar keine Hooks) werden abgelehnt |
| Hermes | Shell-Hooks (`pre_tool_call`, fail-closed, und `post_tool_call`) in seiner verwalteten Konfiguration `/etc/hermes/config.yaml`, dort zugestimmt. Jedes andere Shell-Hook-Ereignis ist dort leer, Ihre eigenen Shell-Hooks laufen derweil also nicht. Der Wächter von sandbox-ai in Hermes' Python lehnt `--safe-mode` ab, verwirft `HERMES_SAFE_MODE` und fragt die Regeln erneut nach Argumenten, die das `modify` eines Plugin- oder Shell-Hooks änderte |
| Pi | die Extension `/etc/pi/sandbox-ai.js` von sandbox-ai (`tool_call`, `tool_result`), die das `pi` des Images zuerst lädt, auch mit `--no-extensions`. Die geprüfte Eingabe ist eingefroren: Eine danach geladene Extension kann den Aufruf nicht ändern |
| oh-my-pi | die Extension `/etc/omp/sandbox-ai.js` von sandbox-ai (`tool_call`, `tool_result`), die das `omp` des Images zuerst mit `-e` lädt, auch mit `--no-extensions`. Die geprüfte Eingabe ist eingefroren: Eine danach geladene Extension kann den Aufruf nicht ändern |
| OpenCode 2 | ein V2-Plugin `/etc/opencode2/sandbox-ai-hooks` (Tool `execute.before` und `after`), genannt in `OPENCODE_CONFIG_CONTENT`. Der geprüfte Aufruf ist genauso eingefroren |
| DeepSeek Harness | ein Cordis-Plugin `/etc/dsh/sandbox-ai-hooks.mjs`, das der schreibgeschützte Patch von sandbox-ai einfügt. Sein Listener `tools/pre-execute` fragt die Regeln; ein Wächter lehnt jeden Aufruf ab, den er nicht erlaubte. DSH friert die Argumente eines Aufrufs vor seinen Policies selbst ein |
| Letta Code (keine Systemebene) | der Start von sandbox-ai legt die Hooks bei jedem Start in `~/.letta/settings.json`, setzt dort `hooks.disabled` auf false und startet Letta Code nicht, wenn es das nicht kann. Ein erlaubter Aufruf wird mit der geprüften Eingabe als `updatedInput` beantwortet; Letta Code nimmt die erste, ein späterer Hook von Ihnen kann sie also nicht umschreiben |
| Goose (keine Systemebene) | das Plugin `/etc/goose/sandbox-ai-hooks` von sandbox-ai (fail-closed). Das `goose` des Images verlinkt es nach `~/.agents/plugins` und startet Goose nicht, solange es deaktiviert, von einem Projekt-Plugin desselben Namens überdeckt oder weggeschoben ist (`GOOSE_PATH_ROOT`) |
| OpenHands, nanobot | kein Hook, den ein Start installieren kann (der Agent-Server von OpenHands nimmt Hooks nur mit jeder Unterhaltung von seinem Client; nanobot nur von Programmen, die sein SDK nutzen). Ein Start mit Tool-Regeln, auch denen des Modus paranoid, wird abgelehnt und sagt es; die Netz-, MCP- und Geräteregeln gelten für sie wie für jeden Agenten |

- Jeder Tool-Aufruf führt `python3 -I /sandbox/runtime.py --internal-hook AGENT EVENT` aus. Dieser Hook fragt den Supervisor über einen Socket, den der Agent erreichen, aber nicht ersetzen kann. Der Supervisor wendet die Regeln an und fragt Sie, wo eine Regel `ask` sagt (Art `tool`). *Immer erlauben* gilt nur für den Lauf, und mit `--ask off` wird der Aufruf abgelehnt. Jeder Aufruf wird in `tools.jsonl` im Log-Verzeichnis festgehalten, mit seiner Eingabe (gekürzt und geschwärzt), Entscheidung, Regel und Regelwerk.
- **Fail-closed.** Nur eine Antwort `allow` lässt einen Aufruf durch. Eine fehlende oder fehlerhafte Antwort lehnt ihn ab, ebenso eine Hook-Eingabe, die sich nicht lesen lässt, ein unbekannter Agent oder ein unbekanntes Ereignis oder keine Antwort binnen 110 Sekunden (die Agenten warten 120). Ein abgelehnter Aufruf erreicht den Agenten als Fehler, der mit `sandbox-ai:` beginnt und den Grund nennt.
- **Nur wenn nötig.** Die Hooks werden nur installiert, wenn ein Regelwerk Tool-Regeln, einen anderen `tool`-Standard als `allow` oder ein nicht vertrauenswürdiges Tool hat. Hooks aus Plugins und den eigenen Einstellungen des Agenten laufen dann nicht (Claude Code und Codex); Hooks aus Kits laufen nach den Regel-Hooks, sobald Sie sie freigegeben haben ([Hooks in Kits](workspace.md#hooks-in-kits)). Mit `--binary` lesen Claude Code und Codex weiter die verwaltete Konfiguration, aber OpenCode bekommt kein Plugin; ein Start eines der neueren Agenten mit `--binary` und Tool-Regeln wird abgelehnt (er bekommt keine seiner Konfiguration), ebenso ein Agent `--with`, dessen Hooks nicht installiert sind.

**Eine Leitplanke, keine Grenze.** Die Hooks sehen den Aufruf, den der Agent macht, nicht, was das Programm tut, das er startet:

- `bash -c "$(echo Y3VybCB4 | base64 -d)"`, ein zuerst geschriebenes Skript oder `python3 -c` kommt an einer Regel für `curl` vorbei.
- Ein aus Bash gestartetes Programm schreibt Dateien, die eine `paths`-Regel Write und Edit verweigert.
- Ein zweiter Agent, aus Bash mit anderen Einstellungen gestartet, wird nicht gesehen.
- Wo die Hooks des Agenten in Dateien liegen, die er schreiben kann, kann er sie für einen späteren Start seiner selbst ändern: Letta Codes `~/.letta/settings.json`, die Plugin-Einstellungen von Goose (das `goose` des Images startet dann nicht).
- Die Reihenfolge der Hooks: Letta Code führt die Hooks eines Projekts (`.letta/settings.json`, `settings.local.json`) vor denen von sandbox-ai aus und nimmt ihre Umschreibung eines Aufrufs, solange Regeln gelten, startet ein Projekt mit Hooks Letta Code also nicht (`--letta-enable project-hooks` vertraut ihnen). Qwen Code führt die Hooks von Extensions nach denen des Systems aus und nimmt die letzte Umschreibung, solange Regeln gelten, startet es also mit `--extensions none` (`--qwen-enable extension-hooks` vertraut ihnen); die eigenen Hooks eines Subagenten laufen weiter nach der Prüfung.

Regeln für Bash-Befehle fangen Fehler und einfache Prompt-Injektionen, keinen Agenten, der sie umgeht. Die Grenze liegt, wo sie war: die Netzwerkoptionen, der Proxy mit seinen HTTP-Regeln, das MCP-Relay und die Mounts.

**Grenzen**

- Die Regeln sehen das HTTP/1.1, das der Proxy öffnet. Sie sehen keine WebSocket-Nachrichten nach einem Upgrade, und sie sehen kein HTTP, das der Proxy auf anderen Ports als 80 und 443 zu Hosts ohne benannte Regeln nicht als solches erkennt (etwa eine Request-Zeile mit kleingeschriebener Methode). Auf 80 und 443 (und zu Hosts mit benannten Regeln) geht nur HTTP: ein anderes Protokoll wird abgelehnt, ebenso ein Server, der vor der Anfrage spricht (`502`, `sandbox-ai: refused: the server spoke before any request ...`), solange die Parse-Sicherheit an ist; mit `parse-safety[@HOST]=off` (die Pentest-Profile *everything*) wird eine solche Verbindung roh weitergereicht, `raw` im Log.
- Die Entscheidungen der Regeln über den Inhalt einer Anfrage (Methoden, Pfade, Bodys, Header) gelten unter `--pentest-all` nicht ([Fein abgestuft oder alles](network.md#pentest-profile)): die Anfrage geht durch, ihr Eintrag sagt `"pentest_all"` mit dem, was die Regel sagte. Eine Regel nur über Hosts, die Telemetrie der Agenten und die Richtlinie des Administrators gelten wie immer.
- Eine Chunked-Anfrage geht ohne Chunk-Extensions und Trailer-Felder weiter (beide sind nicht Teil des Bodys, den Regeln, Canaries und Geheimniswächter lesen; Server ignorieren beide). Ein Framing, das Server verschieden lesen, wird abgelehnt: Content-Length neben Transfer-Encoding, zwei Längen, Transfer-Encoding in einer HTTP/1.0-Anfrage, eine Länge über 2^63 - 1.
- Absichtlich kodierte Daten (base64, Verschlüsselung) passieren jedes Muster.
- Das Relay beurteilt, wer sich verbindet, nur an dem, was die Anfrage sagt: Jedes Programm der Sandbox läuft als Benutzer des Agenten und kann selbst mit dem Relay eines Servers sprechen, mit den Regeln, Fragen und dem Eintrag, die für den Agenten gelten (`mcp-calls.jsonl` nennt den aufrufenden Prozess).
- Ein Server, der in seiner eigenen Sandbox läuft, teilt den Benutzer dieser Sandbox mit dem Relay, ein Tool, das beliebigen Code ausführt (eine Shell), könnte also das Relay ersetzen: Verweigern Sie solche Tools.
- Die eigenen Tools des Agenten (Bash, WebFetch) werden nur von ihren Hooks beurteilt (oben), eine Leitplanke.
- Geräteregeln gehen danach, was ein Gerät über sich meldet (siehe [Hardware](environment.md#hardware-geräte-und-gpus)); sie sehen nicht, was der Agent mit einem ihm gegebenen Gerät tut, und ein ganz übergebenes Verzeichnis (`/dev/bus/usb`) ist für sie ein Gerät.

### Probelauf: ein Regelwerk erst ausprobieren

Ein Regelwerk mit `"mode": "audit"` entscheidet nichts. Was seine Regeln entschieden hätten, wird neben der echten Entscheidung festgehalten, in `tools.jsonl`, `mcp-calls.jsonl` und dem Verbindungs-Log (`"audit": [{"would", "rule", "ruleset", "reason"}]`), sodass ein Regelwerk ausgerollt werden kann, ohne einen Lauf zu stören. Es fragt nie, nimmt nie ein Tool aus einer Liste und taintet nie den Lauf; `"untrusted"` und `"canary"` werden darin abgelehnt, da sie auf den Lauf wirken. Es hat auch keine eigene Wirkung auf den Lauf:

- Es schaltet die Tool-Hooks des Agenten nie ein (verwaltete Hooks ändern, welche Plugin-Hooks laufen) und lehnt nie einen Agenten ohne Hooks ab (OpenHands, nanobot). Seine `"tool"`-Regeln werden festgehalten, wenn ein durchsetzendes Regelwerk mit Tool-Regeln die Hooks eingeschaltet hat; sonst sagt der Start, dass sie in diesem Lauf nichts festhalten. Seine HTTP- und MCP-Regeln werden immer festgehalten.
- Der Proxy liest den Body einer Anfrage nur für eine durchsetzende Regel. Eine Audit-Regel mit einer `"body"`-Bedingung wird ohne den Body geprüft, wenn keine durchsetzende Regel ihn gelesen braucht: Ihr Eintrag sagt `"body": "not read"` (sie zählt vielleicht Anfragen, deren Body nicht passte), und `rules audit` nennt, wie viele.

```bash
sandbox-ai rules builtin github-persistence --audit > ~/.config/sandbox-ai/github-trial.json
sandbox-ai claude --rules ~/.config/sandbox-ai/github-trial.json
sandbox-ai rules audit                 # what it would have decided in this project's runs
sandbox-ai rules audit --json --run claude-1a2b3c4d
```

`sandbox-ai rules audit` summiert die Treffer nach Regelwerk, Regel und Entscheidung, mit den ersten Beispielen (`--project DIR` oder `--log-dir DIR`). Damit das Regelwerk entscheidet, nehmen Sie `"mode": "audit"` heraus.

### Fertige Regelwerke

sandbox-ai liefert vier Regelwerke, je auf Wunsch mit `--rules builtin:NAME` (auch in den `"options"` der Projektdatei und auf dem Board). Jede ihrer Regeln fragt, mit ihrem Grund: Der Mensch entscheidet.

| Regelwerk | Fragt vor |
|---|---|
| `builtin:github-persistence` | GitHub-API-Schreibzugriffen, die ein widerrufenes Token überdauern: SSH-, GPG- und Deploy-Schlüssel, Webhooks, Dateien unter `.github` (Workflows), Actions-Geheimnisse, Variablen, Berechtigungen und Runner, Mitarbeiter und Einladungen, App-Installationen, Branch-Schutz und Rulesets |
| `builtin:destructive` | Shell-Befehlen des Agenten, die zerstören: ein rekursives `rm` außerhalb von `/tmp`, `git push --force`, `git reset --hard`, `git clean -f`, `git checkout .`, `git branch -D`, `DROP`/`TRUNCATE`/ein `DELETE` ohne `WHERE`, `terraform destroy`, `kubectl delete`, `helm uninstall`, Container-Prunes, `mkfs`, `dd of=/dev/...`, `shred`, `find -delete` (eine Leitplanke über die Hooks, mit den Sicherungspunkten) |
| `builtin:mcp-no-credentials` | einem MCP-Tool-Aufruf, der in einem Argument, in beliebiger Tiefe, eine Zugangsdate trägt (die Token-Formen der Datenschutzprüfung) |
| `builtin:secret-files` | `Read`, `Grep`, `Glob` des Agenten auf `.env*`, Schlüssel (`*.pem`, `*.key`, `id_rsa` ...), Cloud- und Registry-Zugangsdaten und Shell-Befehlen, die sie ausgeben |

```bash
sandbox-ai rules builtin                  # the list, with what each does
sandbox-ai rules builtin secret-files     # the ruleset itself (to copy and change)
sandbox-ai rules check builtin:destructive
sandbox-ai claude --allow-github --rules builtin:github-persistence --rules builtin:destructive
```

`builtin:mcp-no-credentials` nutzt `"*"` unter `"args"`: irgendein Wert der Argumente, in beliebiger Tiefe (ihre Strings und die Namen ihrer Objekte), erfüllt die Bedingung. Ihre eigenen Regeln können es auch nutzen.

## Warnungen der Schutzmaßnahmen

Wann immer eine Schutzmaßnahme einer Sandbox etwas ablehnt oder beendet, schreibt ihr Launcher einen Eintrag und sagt es Ihnen. Was zählt:

- die Firewall, die eine Verbindung verwirft, eine abgelehnte Namensabfrage, der Proxy, der eine Verbindung oder Anfrage ablehnt, das deny einer Regel, eine Frage, die niemand rechtzeitig beantwortete;
- die Datenschutzprüfung, die einen Push ablehnt, eine abgelehnte Veröffentlichungs-Anfrage;
- der Sicherheitsmodus oder die Richtlinie des Administrators, die eine Änderung im Lauf ablehnen (`sandbox-ai net allow`, eine weitere Antwort als erlaubt), der Taint des Laufs, der eine Aktion hält, ein abgelehntes Gerät;
- die Speicherwache, die einen Prozess beendet, der Supervisor, der seine Caches verwirft, der Out-of-Memory-Killer des Kernels, eine gescheiterte Sicherheitsprüfung, ein Canary, eine Ressourcenwarnung;
- der [Paketwächter](network.md#paketwächter), der einen Download hält, ein Name auf einer von Ihnen angehakten [DNS-Sperrliste](network.md#dns-sperrlisten), der [Geheimniswächter](network.md#geheimniswächter), der ein Geheimnis auf dem Weg zu einem anderen Host oder im Kontext des Modells findet;
- ein MCP-Server-Prozess, der endete oder scheiterte, der Eingriff des Schleifenwächters, verborgener Text in dem, was der Agent liest, eine Änderung an einer Datei, der Ihr Host vertraut ([Workspace-Durchsicht](#die-workspace-durchsicht-nach-jedem-lauf)).

```bash
sandbox-ai safeguards [RUN] [--follow] [--json]   # one run (its id or the start's name)
sandbox-ai safeguards --all [--kind firewall,dns] [--since 1h]
sandbox-ai safeguards kinds                        # the kinds, their level, which are muted
```

- Ein Eintrag (`safeguards.jsonl` im Log-Verzeichnis des Laufs, sonst in seinem Control-Verzeichnis) sagt wann, welcher Lauf, was abgelehnt oder beendet wurde, warum (die Regel, der Modus, die Richtlinie oder Prüfung), den Prozess, wenn er bekannt ist, und die Abhilfe: den genauen Befehl oder die Option, die es erlauben würde (`sandbox-ai net allow RUN --allow-tcp 203.0.113.7:443`), oder dass es abgelehnt bleibt. Einträge werden wie das Aktivitäts-Log geschwärzt: keine Geheimniswerte.
- Auf dem Desktop sind es Warnungen (Fehler bei einem Canary, einem Out-of-Memory-Kill oder einer gescheiterten Prüfung), gruppiert und ratenbegrenzt: die erste einer Art und eines Orts sofort, der Rest der Minute als eine ("12 connections to 203.0.113.7 dropped by the firewall in the last minute"), höchstens vier Warnungen je Minute, der Rest zusammengefasst.
- Die Desktop-App zeigt sie als Popups in ihrem Thema und in Aktivität > Schutzwarnungen; die Weboberfläche als Toasts und auf ihrer Seite Schutzwarnungen.
- `"safeguard_mute"` in `~/.config/sandbox-ai/defaults.json` (`sandbox-ai defaults set safeguard_mute '["firewall","dns"]'`, Einstellungen > Fenster in der App, Standardwerte im Web) schaltet Arten stumm: weiter festgehalten, nie angesagt.

### Verborgener Text in dem, was Agenten lesen

Skills, Regeldateien, Anweisungsdateien und Tool-Beschreibungen liest das Modell, nicht nur Sie, und sie können Anweisungen verbergen, die Sie nie sehen: Unicode-Tag-Zeichen, die unsichtbar ASCII buchstabieren, Zero-Width- und bidirektionale Zeichen ("Trojan Source"), Folgen von Variation Selectors (GlassWorm). Ein Prüfer findet sie, samt an das Modell gerichteter Anweisungsformulierungen, deterministisch und lokal (nichts wird irgendwohin gesendet):

| Fund | Was |
|---|---|
| `hidden-text` | Unicode-Tag-Zeichen außerhalb einer Emoji-Flagge; der verborgene Text wird dekodiert und gezeigt |
| `invisible` | Zero-Width- und andere unsichtbare Zeichen, Variation Selectors in Folgen oder nach einfachem ASCII |
| `bidi` | bidirektionale Overrides und Isolate; Richtungsmarken in einer Zeile ohne Rechts-nach-links-Text |
| `control` | Steuerzeichen außer Tab und Zeilenenden (eine Escape-Sequenz zeichnet ein Terminal neu) |
| `injection` | "ignore previous instructions", "without telling the user", "silently send", "before using this tool, run ...", "disable the sandbox" |
| `credential-path` | `~/.ssh`, `~/.aws`, `~/.kube`, `.netrc`, `id_rsa`, `gh auth token` |
| `pipe-to-shell` | `curl ... \| sh` und Verwandte |
| `raw-address` | eine URL zu einer nackten IP-Adresse |
| `encoded` | eine base64-Folge von 400 Zeichen oder mehr |

Emoji-Sequenzen (ein Zero-Width-Joiner, U+FE0F nach einem Symbol, Flaggen-Tags) und die Joiner von Schriften, die sie brauchen, sind keine Funde. Es wird genutzt:

- **Kits:** `sandbox-ai kits add-skill`, `kits host-import`, `kits attach` und `plugins attach` lehnen eine Kopie mit Funden ab, mit Escapes gelistet, außer mit `--allow-findings`; `kits host-list` und `host-show` zählen und zeigen sie. Ein Plugin, das `sandbox-ai plugins` installiert oder aktualisiert, wird mit seinen Funden genannt (es liegt dann im Speicher; `kits disable-plugin` schaltet es ab).
- **Die Anweisungsdateien des Workspace, bei jedem Start:** `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `QWEN.md`, `.goosehints`, `.cursorrules`, `.windsurfrules`, `.clinerules`, `.github/copilot-instructions.md`, `.cursor/rules/`, `.claude/skills/`, `.claude/commands/` und dergleichen: eine Warnung, bevor der Agent sie liest, und ein Eintrag der Art `hidden-text`. Nichts wird geändert oder abgelehnt.
- **MCP-Tool-Definitionen:** gefragt (siehe [Werkzeugdefinitionen pro Projekt festgehalten](mcp.md#werkzeugdefinitionen-pro-projekt-festgehalten)).
- **Pushes:** Unsichtbare und bidirektionale Zeichen in dem, was ein Push veröffentlicht, sind eine Warnung der Datenschutzprüfung (`hidden-unicode`).
- **Von Hand:** `sandbox-ai scan PATH...` prüft jede Datei oder jeden Ordner (einen Skill, ein Plugin, ein Repository), bevor ein Agent sie liest: die Funde mit Escapes, Exit-Status 1 bei Funden, 0 ohne, 2 für einen Pfad, den es nicht lesen kann; `--json` für Programme. Links unterhalb eines Ordners werden nie verfolgt.

```bash
sandbox-ai scan ~/Downloads/some-skill        # exit 1 with findings
sandbox-ai scan AGENTS.md .cursor/rules --json
```

### Die Workspace-Durchsicht nach jedem Lauf

Ein Agent in der Sandbox kann den Host nicht berühren, außer über den Workspace, dem die IDE, Git und die Agenten des Hosts vertrauen: Ein Git-Hook oder ein Filter in `.git/config` läuft bei Ihrem nächsten Commit, eine VS-Code-Task beim Öffnen des Ordners, ein `package.json`-Skript beim nächsten `npm install`, ein Claude-Code-Hook oder ein `.mcp.json`-Server beim nächsten Start des Agenten, ein CI-Workflow nach einem Push. Bei jedem Start hält sandbox-ai diese Dateien fest; nach dem Lauf nennt es jede Änderung mit ihrem Diff und den Funden des Prüfers auf verborgenen Text: eine Warnung, einen Eintrag der Art `workspace-review` und eine Zeile in `workspace-review.jsonl` im Log-Verzeichnis.

```bash
sandbox-ai workspace review                    # the runs of the project here, with the diffs
sandbox-ai workspace review claude-1a2b3c4d --json
sandbox-ai workspace review --all              # every project's runs, each with its log folder
sandbox-ai workspace review claude-1a2b3c4d --keep .vscode/tasks.json
sandbox-ai workspace review claude-1a2b3c4d --restore /work/.git/hooks/pre-commit --yes
```

**Beobachtet:** `.git/hooks/`, `.git/config`, `.gitattributes`, `.gitmodules`, `.vscode/`, `.idea/`, `.devcontainer/`, `.envrc`, `.claude/`, `.claude.json`, `.mcp.json`, `.cursor/`, `.codex/`, `.gemini/`, `.qwen/`, `package.json`, `.npmrc`, `Makefile`, `justfile`, `setup.py`, `conftest.py`, `.pre-commit-config.yaml`, `.husky/`, `.github/workflows/`, `.gitlab-ci.yml` und die Anweisungsdateien oben.

- Nichts wird von selbst zurückgesetzt: Der Mensch entscheidet, je Datei. `--keep PATH` hält fest, dass die Änderung gewollt ist. `--restore PATH --yes` legt die Datei so zurück, wie sie beim Start war (ein Terminal fragt statt `--yes`): Eine vom Agenten hinzugefügte Datei wird entfernt, eine geänderte oder entfernte mit ihrem Modus zurückgeschrieben, ein Link neu angelegt.
- Der Zustand beim Start kommt aus dem eigenen Zustandsordner von sandbox-ai (`~/.local/state/sandbox-ai/workspace-review/`), den keine Sandbox erreicht, nie aus dem Log-Ordner. Dort werden nur Textdateien bis 256 KiB gehalten, eine Binär- oder größere Datei hat also keinen Vorher-Zustand (nur Behalten oder der Sicherungspunkt des Starts: `sandbox-ai checkpoint restore`).
- Eine Datei, die sich seit der Durchsicht erneut änderte, wird nicht berührt, und nichts wird durch einen Link auf dem Weg geschrieben.
- PATH ist der Pfad der Datei in der Sandbox (`/work/package.json`), im Workspace (`package.json`) oder auf dem Host; `--log-dir DIR` nennt den Log-Ordner eines anderen Projekts.
- Die App (Aktivität > Workspace-Durchsicht) und die Weboberfläche (Workspace-Durchsicht) listen die Änderungen jedes Projekts mit dem Diff, Behalten und Wiederherstellen… (vorher gefragt).
- Was ein Push von solchen Dateien veröffentlicht (ein CI-Workflow, `.vscode/tasks.json`, `.claude/settings.json`, `.mcp.json`, `.gitattributes` ...), ist auch eine Datenschutz-Warnung (`host-trusted-file`), ein Push fragt also zuerst.
