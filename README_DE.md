# sandbox-ai

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-wortmarke-dunkel.svg">
    <img src="docs/assets/logo-wortmarke-hell.svg" alt="sandbox-ai" width="320">
  </picture>
</p>

[English](README.md) · [Schnellstart-Tutorial](QUICKSTART_DE.md) · [Vollständige Anleitung](docs/guide/de/README.md) · [Lernvideo](docs/video/README.md)

![Die Desktop-App von sandbox-ai: eine Sandbox auf dem Board zusammengestellt](docs/screenshots/board-de.png)

**Eine Zentrale für KI-Agenten: auf diesem Rechner oder auf jedem Host, den Sie verwalten, abgeschottet, beobachtet,
und gefragt, bevor etwas hinausgeht.**

> Machen Sie sich nichts vor: Dieses Werkzeug ist riesig - wir haben für Ihre ersten Schritte nur alles versteckt ;-)
> Alles steht in der [vollständigen Anleitung](docs/guide/de/README.md).

## Warum sandbox-ai

1. **Fünfzehn Agenten, ein Ort.** Claude Code, Codex, OpenCode, Hermes Agent, Qwen Code, Goose, OpenHands, Pi, oh-my-pi, Mistral Vibe, ZCode und mehr, jeder mit eigenem Login, eigenen Kits und MCP-Servern.
2. **Zwei Sandbox-Schichten, geprüft.** Rootless Podman oder Bubblewrap, darin Firejail; der Lauf bricht ab, wenn die Isolation nicht bestätigt ist. Kein stiller Rückfall.
3. **Nichts geht ungefragt hinaus.** Netzwerk standardmäßig zu, Freigaben pro Host, und für alles andere eine Frage auf Ihrem Desktop.
4. **Geheimnisse betreten die Sandbox nie.** Der Proxy setzt API-Schlüssel sowie Git- und Registry-Logins erst auf der Leitung ein; der Agent sieht Platzhalter.
5. **Jeder Push geprüft.** Jedes `git push` und jede Veröffentlichung wird auf Geheimnisse und private Daten geprüft, bevor der Server sie sieht.
6. **Sie sehen alles.** Verbindungen mit dem Prozess dahinter, Prompts, Tool-Aufrufe und Dateien, live; Köder-Dateien melden einen Agenten, der nach Zugangsdaten sucht.
7. **Board oder Text.** Ein Setup mit Sicherheitswert zusammenziehen oder die genaue Kommandozeile schreiben; beide Ansichten bleiben im Gleichschritt.
8. **Viele Rechner, ein Fenster.** Andere Hosts und LXC-Container über SSH verwalten, aus der App oder der Weboberfläche (Passwort und TOTP).
9. **Teams und lange Läufe.** Lösbare Sitzungen, Agenten-Teams, lokale oder entfernte LLMs, Tor und VPN, GPUs und USB-Geräte nach Regel, ARTEX neben einem Agenten für Pentests.
10. **Sicher als Vorgabe, streng auf Wunsch.** Sicherheitsmodi von `lax` bis `paranoid`, Regelsätze, Taint des Laufs und die Richtlinie des Administrators.

| | | |
|---|---|---|
| ![Sitzungen](docs/screenshots/sandboxes-de.png) **Sitzungen**: alles, was läuft | ![Freigaben](docs/screenshots/approvals-de.png) **Freigaben**: was Agenten fragen, ein Klick | ![Verbindungen](docs/screenshots/connections-de.png) **Verbindungen**: jede Anfrage und ihr Prozess |

Die Bilder zeigen gestellte Demodaten.

## Schnellstart

Linux (rootless Podman oder Bubblewrap mit Firejail) oder macOS (eine rootless `podman machine`).

```bash
curl -fsSL https://github.com/c0decave/sandbox-ai/releases/latest/download/install.sh | bash   # installieren (oder AppImage / .app)
sandbox-ai doctor                      # was auf diesem Host fehlt, mit dem Befehl, der es behebt
sandbox-ai build claude                # das Image des Agenten (oder codex, opencode, ... oder all)
sandbox-ai install --plan             # oder alles auf einmal (Images, MCP-Server, Toolchains): erst die Größen; install.sh --full
sandbox-ai login claude                # einmal, außer Sie sind auf diesem Host bei Claude Code angemeldet
sandbox-ai claude -w ~/src/meinprojekt # der Agent in seiner Sandbox; Ctrl-b d löst, er arbeitet weiter
sandbox-ai-app                         # die Desktop-App: Board, Sitzungen, Terminals, Freigaben, Hilfe
```

In der App: Projektordner öffnen, das Setup auf dem **Board** zusammenziehen (oder in der Ansicht **Experte** tippen), **Start** drücken und unter **Freigaben** beantworten, was der Agent fragt. **Hilfe → Touren ▸** führt durch den ersten Start.

## Dokumentation

| Lesen | Wofür |
|---|---|
| [Schnellstart-Tutorial](QUICKSTART_DE.md) | fünfzehn Minuten von der Installation bis zum laufenden Agenten |
| [Installation und Images](docs/guide/de/install.md) | Voraussetzungen, vier Wege zur Installation, Updates, Images |
| [Einen Agenten starten](docs/guide/de/start.md) | jede Startoption, mit Beispielen |
| [Netzwerk, VPN und Proxy](docs/guide/de/network.md) | was ein Agent erreichen darf |
| [Freigaben und Regelsätze](docs/guide/de/approvals.md) | wie eine gesperrte Anfrage zur Frage wird |
| [MCP-Server](docs/guide/de/mcp.md) | lokale MCP-Server hinzufügen, signieren und verbinden |
| [Sicherheit](docs/guide/de/security.md) | Modi, Isolation, Geheimnisse, Köder-Dateien |
| [Desktop-App und Weboberfläche](docs/guide/de/interfaces.md) | die grafischen Wege zu arbeiten |
| [Optionsübersicht](docs/guide/de/reference.md) | jede Option des Starters nach Thema |
| [Fehlersuche](docs/guide/de/troubleshooting.md) | wenn etwas fehlschlägt, und die bekannten Grenzen |
| [Alle Seiten der Anleitung](docs/guide/de/README.md) | Hosts, LLM-Server, Protokolle, Hardware und der Rest |

Nehmen Sie etwas anderes, wenn Sie Schutz vor Kernel-Exploits brauchen (eine VM) oder unter Windows arbeiten.

MIT-Lizenz. [Releases](https://github.com/c0decave/sandbox-ai/releases) · [Integrationen](INTEGRATIONS_DE.md)
