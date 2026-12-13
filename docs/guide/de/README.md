# sandbox-ai Anleitung

[English](../README.md) · [README](../../../README_DE.md) · [Schnellstart-Tutorial](../../../QUICKSTART_DE.md)

Die Anleitung hinter der kurzen README: eine Seite je Thema, jede mit kurzer Zusammenfassung und Inhaltsverzeichnis am Anfang. Beginnen Sie mit der Seite, die Sie brauchen; Sie müssen sie nicht der Reihe nach lesen.

| Seite | Worum es geht | Kapitel |
|---|---|---|
| [Überblick](overview.md) | Was sandbox-ai ist, für wen es gedacht ist, und ein Blick in die App. | Ein Blick in die App |
| [Installation und Images](install.md) | Voraussetzungen, die vier Wege zur Installation, Updates, der Befehl `sandbox-ai` und die Images der Agenten. | Voraussetzungen; Installation und Updates; Der Befehl sandbox-ai; Images bauen und aktualisieren |
| [Einen Agenten starten](start.md) | Jede Art, einen Agenten zu starten, und jede Startoption, mit Beispielen. | Agent starten |
| [Sitzungen und Projekt-Setup](sessions.md) | Namen, Lösen, Behalten und Fortsetzen eines Starts; tmux-Modus; Projektkonfiguration und Assistent. | Jeder Start: Namen, lösen, aufbewahren, fortsetzen; tmux-Modus; Projektkonfiguration und Wizard |
| [Arbeitsordner, Logins und Kits](workspace.md) | Was der Agent sieht (Mounts), wie er sich anmeldet, und die Kits, das Gedächtnis und die Plugins, die er bekommt. | Workspaces und Mounts; Anmeldung und Zustand; Kits, Projekt-Memory und Plugins |
| [Netzwerk, VPN und Proxy](network.md) | Was der Agent erreichen darf: Netzwerkrichtlinie, VPN und Tor und der Verbindungs-Proxy, der jede Anfrage prüft. | Netzwerkregeln; VPN; Verbindungs-Proxy |
| [LLM-Server](llm.md) | Lokale und entfernte LLM-Server für die Agenten: eintragen, nutzen und einstellen. | LLM-Server: lokal und entfernt |
| [MCP-Server](mcp.md) | Lokale MCP-Server: hinzufügen, signieren, starten, begrenzen und mit einem Agenten verbinden. | Lokale MCP-Server |
| [SSH-Schlüssel, die der Agent nie sieht](ssh.md) | Der SSH-Proxy (Standard), der MCP-Server und der Schlüssel-Container: gewöhnliches ssh für den Agenten, alles aufgezeichnet, von Ihnen live beobachtet, mit Eingaben versehen und beendet. | Die drei Modi; Schnellstart; Was aufgezeichnet wird; Zusehen, tippen, beenden; Shells und Weiterleitungen; Hostschlüssel und Kryptografie; Grenzen |
| [Die Prompt-Bibliothek](prompts.md) | Gespeicherte Anweisungen und erste Prompts für Ihre Agenten: Vorlagen und eigene, dem eingebauten Prompt angehängt oder ihn ersetzend, je Start, Projekt, Vorlage oder Voreinstellung. | Zwei Arten; Verwenden; Angehängt oder ersetzend; Eigene, Vorlagen, Import und Export; In der App und in Teams |
| [Andere Hosts](hosts.md) | Andere Rechner und LXC-Container über SSH verwalten. | Andere Hosts |
| [Freigaben, Regelsätze und Warnungen](approvals.md) | Wie eine gesperrte Anfrage zur Frage wird, die Regelsätze, die erlauben, fragen oder verbieten, und die Warnungen. | Rückfragen und Browser-Anfragen; Regelwerke; Warnungen der Schutzmaßnahmen |
| [Protokolle, Aktivität und Datenschutz](observe.md) | Was Sie von einem Lauf sehen (Protokolle, Aktivität, Berichte), Zeitpläne, Telemetrie und die Datenschutzprüfung vor einem Push. | Egress- und Dateizugriffs-Logs; Aktivität der Agenten; Telemetrie der Agenten; Datenschutzprüfung vor dem Veröffentlichen; Berichte; Geplante Läufe |
| [GUI-Apps, Toolchains und Hardware](environment.md) | Browser und GUI-Apps in der Sandbox, eingebundene Build-Werkzeuge sowie Geräte und GPUs. | GUI-Programme und Browser; Toolchains: Bauwerkzeuge zum Einhängen; Hardware: Geräte und GPUs |
| [Sicherheit](security.md) | Sicherheitsmodi, die Isolation der Sandbox, Köder-Dateien, Geheimnisse, Limits und die Richtlinie des Administrators. | Sicherheitsmodi; Die Isolation der Sandbox; Container in der Sandbox; Ressourcenlimits; Richtlinie des Administrators; Agenten ohne Rückfragen; Köderdateien (Canaries); Geheimnisse |
| [Weboberfläche und Desktop-App](interfaces.md) | Die zwei grafischen Wege zu arbeiten: die Weboberfläche und die Desktop-App. | Weboberfläche; Desktop-App |
| [Optionsübersicht](reference.md) | Jede Option des Starters, nach Thema gruppiert. | Optionsübersicht |
| [Tests, Fehlersuche und Grenzen](troubleshooting.md) | Wie Sie eine Installation testen, was Sie tun, wenn etwas fehlschlägt, und was noch nicht geht. | Tests; Fehlersuche; Grenzen und offene Arbeiten |

Weitere Dokumente: [Schnellstart-Tutorial](../../../QUICKSTART_DE.md) · [Integrationen](../../../INTEGRATIONS_DE.md) · [Proxmox LXC](../../../PROXMOX_LXC_DE.md) · [Lernvideo](../../video/README.md) · [Release-Notes](../../releases/)
