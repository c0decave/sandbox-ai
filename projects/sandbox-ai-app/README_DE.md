# sandbox-ai-app

Eine Desktop-Oberfläche (Python, Qt/PySide6) für [sandbox-ai](https://github.com/c0decave/sandbox-ai): jede Option in einem Fenster, die Isolation bleibt bei sandbox-ai selbst.

[English](README.md)

![Das Board: eine Sandbox aus Bausteinen, die Sie ziehen und verbinden](docs/screenshots/board-de.png)

| | |
|---|---|
| ![Freigaben](docs/screenshots/approvals-de.png) **Freigaben**: was die Agenten fragen, mit einem Klick beantwortet | ![Verbindungen](docs/screenshots/connections-de.png) **Verbindungen**: jede Anfrage mit ihrem vollständigen Protokoll |

## Warum

- **Jede Option.** Das Formular entsteht aus dem Parser des Launchers: eine neue Option von sandbox-ai erscheint ohne neue App.
- **Zwei Ansichten eines Starts.** *Board* (Bausteine zum Ziehen und Verbinden, mit Sicherheitswert) oder *Experte* (Felder und ganze Befehlszeile); was Sie in einer ändern, steht sofort in der anderen.
- **Nichts, was die Kommandozeile nicht kann.** Jede Aktion führt den Befehl `sandbox-ai` selbst aus; seine Prüfungen gelten für alles.
- **Freigaben mit einem Klick.** Verbindungen, Namensauflösungen, Pushes und URLs, nach denen Sandboxen fragen: einmal, für diesen Lauf oder immer erlauben, oder ablehnen; Benachrichtigungen in Ihrem Design.
- **Sehen, was geschah.** Verbindungen, Aktivität (Eingaben, Werkzeugaufrufe, Dateien, Netzwerk) und Statistik (Tokens, Hosts, Ablehnungen) je Lauf oder Projekt.
- **Dateien hinein und heraus.** Ein Dateimanager mit zwei Bereichen für Sandbox-Ordner, diesen Rechner und entfernte Systeme über SSH, mit Editor und Markdown-Ansicht.
- **Vorlagen.** Eine Galerie fertiger Boards (einfach bis komplex) mit Platzhaltern für das, was nur Sie wissen; eigene Vorlagen lassen sich speichern.
- **Alles drumherum.** Sitzungen, Terminal-Tabs, Images, Kits und Plugins, MCP- und LLM-Server, Zugangsdaten und Geheimnisse, Teams, andere Hosts.
- **Operator-Modus.** Ein eigenes Fenster je Sandbox: ihre Agenten, Dateien, Netzwerk, Fragen und ein Notaus.
- **Leicht zu lernen.** Hilfe und Touren für jede Seite, 19 Farbschemata, Englisch, Deutsch, Polnisch und Finnisch, gut lesbare Schriften.

## Schnellstart

```bash
cd sandbox-ai && ./install.sh --from .      # installiert die App mit (Release: curl ... install.sh | bash)
sandbox-ai-app                              # das Fenster starten
pipx install 'sandbox-ai-app[gui]'          # oder von PyPI, mit der Kommandozeile desselben Releases
sandbox-ai-app --self-test                  # baut das Fenster, lädt den Launcher, Exit 0 bei Erfolg
sandbox-ai-app --version                    # Version, Ordner der App und das geladene sandbox-ai
sandbox-ai-app --operator NAME[@HOST]       # das Fenster für eine Sandbox
sandbox-ai-app --debug                      # jeden Seitenwechsel und Befehl protokollieren (auch SANDBOX_AI_APP_DEBUG=1)
```

- Fertig gebaut: das AppImage (Linux) und `sandbox-ai.app` (macOS) auf der [Release-Seite von sandbox-ai](https://github.com/c0decave/sandbox-ai/releases).
- Tests: `SANDBOX_AI_HOME=/pfad/zu/sandbox-ai QT_QPA_PLATFORM=offscreen python -m pytest`
- Lizenz: MIT (PySide6 steht unter LGPL-3.0 und ist ein eigenes Paket; xterm.js unter MIT).

## Mehr

- Der gesamte deutsche Text, ausführlich: [docs/DE.md](docs/DE.md)
- Englisch: [Installation](docs/INSTALL.md), [Seiten und Operator-Modus](docs/PAGES.md), [Fenster](docs/WINDOW.md), [Vorlagen](docs/PRESETS.md), [Designs](docs/THEMES.md), [Terminals](docs/TERMINALS.md), [Log](docs/LOG.md), [Tests](docs/TESTS.md)
