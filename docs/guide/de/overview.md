# Überblick

[English](../overview.md) · [Übersicht der Anleitung](README.md) · [README](../../../README_DE.md)

Was sandbox-ai ist, für wen es gedacht ist, und ein Blick in die App.

**Auf dieser Seite**

- [Ein Blick in die App](#ein-blick-in-die-app)
  - [Erste Schritte in der App](#erste-schritte-in-der-app)
  - [Warum](#warum)
  - [So bekommen Sie es](#so-bekommen-sie-es)

## Ein Blick in die App

| | |
|---|---|
| ![Die Seite Board](../../../docs/screenshots/board.png) **Board** (ihre Standardansicht): eine Sandbox als Teile zum Ziehen und Verbinden, mit Sicherheitswert | ![Die Ansicht Experte](../../../docs/screenshots/launch.png) **Board, Ansicht Experte**: derselbe Start als Felder und seine Kommandozeile, zum Bearbeiten oder Einfügen |
| ![Sitzungen](../../../docs/screenshots/sandboxes.png) **Sitzungen**: alles, was läuft, egal wie gestartet | ![Freigaben](../../../docs/screenshots/approvals.png) **Freigaben**: was die Agenten fragen, mit einem Klick beantwortet |
| ![Verbindungen](../../../docs/screenshots/connections.png) **Verbindungen**: jede Anfrage mit dem Prozess dahinter | ![Aktivität](../../../docs/screenshots/activity.png) **Aktivität**: Prompts, Tool-Aufrufe, Dateien und Netzwerk je Lauf |
| ![Terminals](../../../docs/screenshots/terminals.png) **Terminals**: in jede laufende Sitzung in einem Tab | ![Kits und Plugins](../../../docs/screenshots/kits.png) **Kits & Plugins**: Skills, Plugins und Hooks für jeden Agenten |
| ![Hosts](../../../docs/screenshots/hosts.png) **Hosts**: andere Rechner über SSH im selben Fenster | ![Hilfe](../../../docs/screenshots/help.png) **Hilfe**: jede Seite und jedes Konzept erklärt, auf Deutsch, Englisch, Polnisch und Finnisch, mit Touren |
| ![Benachrichtigungen](../../../docs/screenshots/notifications.png) **Benachrichtigungen** im Design: Warnungen und Fehler in seinen Farben | ![Weboberfläche](../../../docs/screenshots/web.png) **Weboberfläche**: dasselbe im Browser, mit Passwort und TOTP |

Die Bilder zeigen gestellte Demodaten (ein Projekt in einem temporären Ordner und ein Lauf mit zwei offenen Fragen).

### Erste Schritte in der App

In der App: Projektordner öffnen; auf dem **Board** das Setup zusammenziehen oder auf die Ansicht **Experte**
umschalten (F6) und Agent und Optionen als Felder setzen oder die Kommandozeile tippen - beide Ansichten zeigen
einen Start. **Start** drücken und unter **Freigaben** beantworten, was der Agent fragt.
**Hilfe → Touren ▸** führt durch den ersten Start, die eigene Vorlage, Freigaben und den Rest; F1 startet
die Tour der Seite, auf der Sie sind.


Linux-Starter, die jeden der fünfzehn Agenten (**Claude Code**, **Codex**, **OpenCode** und die anderen oben) in zwei
Sandbox-Schichten ausführen, mit standardmäßig gesperrtem Netz:

```text
Host-Benutzer → rootless Podman-Pod oder Bubblewrap → Firejail → Agent
```

`sandbox-ai AGENT` (jeder der fünfzehn Agenten) führt den Host-Starter `sandbox/agent_sandbox.py` aus; in
die Sandbox wird nur `sandbox/runtime.py` (mit seinen Teilen `runtime_NN_topic.py` und zwei kleinen Helfern) eingeblendet, schreibgeschützt, als
deren Bootstrap. Vor dem Agentstart prüft ein Guard, dass Firejail
zusätzliche Mount- und PID-Namespaces angelegt, alle fünf Capability-Mengen
geleert sowie NoNewPrivs und Seccomp aktiviert hat; jede fehlgeschlagene
Prüfung bricht ab. Ausgehender Verkehr ist per nftables auf den Provider des
Agenten beschränkt, solange Sie ihn nicht erweitern.

### Warum

Ein Agent mit Shell-Zugriff führt aus, was er für eine gute Idee hält, mit den
Rechten Ihres Benutzers: Er kann `~/.ssh` lesen, zu jedem Remote pushen oder
Ihren Code an jeden Host schicken. sandbox-ai gibt ihm nur das
Projektverzeichnis und die Netzziele, die Sie nennen, und macht das prüfbar
statt nur versprochen:

- **Geprüfte Einschränkung.** Der Lauf bricht ab, wenn der Guard Namespaces,
  Capabilities, NoNewPrivs und Seccomp nicht bestätigen kann; kein stiller
  Rückfall.
- **Standardmäßig gesperrtes Netz** mit Freigaben je Host und ein
  Verbindungs-Proxy, der jede Anfrage protokolliert und jeden `git push` über
  HTTP(S) auf Geheimnisse und private Daten prüft, bevor der Server ihn sieht.
- **Fragen statt Scheitern.** Eine Verbindung, die die Optionen nicht erlauben,
  wird zur Frage auf Ihrem Desktop (`sandbox-ai approvals`), mit der fragenden
  Sandbox; Sie erlauben sie einmal, für den Lauf oder für das Projekt.
- **Ihr Agent, wie er ist.** Jeder der fünfzehn Agenten mit eigenem
  Login, Plugins und MCP-Servern, im Terminal, in einer abkoppelbaren
  tmux-Sitzung oder in der [Desktop-App](interfaces.md#desktop-app).

Nehmen Sie etwas anderes, wenn Sie Schutz vor Kernel-Exploits brauchen (eine
VM), unter Windows arbeiten oder weder rootless Podman noch Bubblewrap nutzen
können. Unter macOS laufen die Sandboxen in einer rootless `podman machine`,
bisher mit [Einschränkungen](troubleshooting.md#grenzen-und-offene-arbeiten).

### So bekommen Sie es

```bash
git clone https://github.com/c0decave/sandbox-ai && cd sandbox-ai
./install.sh --from .      # Befehle in ~/.local/bin; später: git pull && ./install.sh --from .
sandbox-ai doctor          # was auf diesem Host fehlt, mit dem Befehl, der es behebt
sandbox-ai build claude    # das Agent-Image (oder: codex, opencode, all)
sandbox-ai login claude    # außer Sie sind auf diesem Host bei Claude Code angemeldet
cd ~/src/myproject && sandbox-ai claude
```

Das [Schnellstart-Tutorial](../../../QUICKSTART_DE.md) führt in fünfzehn Minuten hindurch; das [Lernvideo](../../../docs/video/README.md#deutsch) zeigt die ganze Plattform in vierzehn Kapiteln (Deutsch und Englisch).

Ohne Klonen: [sandbox-ai.pyz, das AppImage oder die macOS-App](install.md#vier-wege-zur-installation), fertig zum Starten.
