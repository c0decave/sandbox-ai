# Die Prompt-Bibliothek

[English](../prompts.md) · [Leitfaden](README.md)

Gespeicherte Prompts für Ihre Agenten: **Anweisungen**, die der Agent in jedem Zug bekommt, und **Aufgaben**, mit denen er startet. Nur fester Text (keine Variablen, keine Platzhalter), pro Benutzer gespeichert, je Start, Projekt, Vorlage oder Voreinstellung angewendet.

- [Zwei Arten](#zwei-arten)
- [Verwenden](#verwenden)
- [Angehängt oder ersetzend](#angehängt-oder-ersetzend)
- [Eigene, Vorlagen, Import und Export](#eigene-vorlagen-import-und-export)
- [In der App und in Teams](#in-der-app-und-in-teams)

## Zwei Arten

- **Anweisungen**: eine System- oder Zusatzanweisung für jeden Zug des Starts. `sandbox-ai AGENT --instructions NAME|DATEI`.
- **Aufgabe**: der erste Prompt des Starts, die Nachricht, an der der Agent arbeitet. `sandbox-ai AGENT --prompt NAME|TEXT`. Ein `NAME` der Bibliothek wird aufgelöst; jeder andere Text bleibt der Text, wie bisher.
- Die eingebauten Vorlagen (schreibgeschützt): Code-Review, Security-Audit, Pentest-Assessment, Refactoring, Dokumentation, jeweils als Anweisungen und als Aufgabe; dazu Persistent assessment review (Anweisungen: Abschluss nur mit Belegen - ein Aufgaben-Ledger außerhalb des Gesprächs, Statuswechsel nur auf Evidenz, unvollständige Abdeckung wird gesagt; für jeden Agenten und jedes Modell, z. B. ein lokales GLM über `--llm`). `sandbox-ai prompts list` zeigt sie und Ihre eigenen.

## Verwenden

```bash
sandbox-ai prompts list                                        # Vorlagen und Ihre eigenen
sandbox-ai claude --instructions "Code review"                 # in jedem Zug gesagt
sandbox-ai codex --instructions ~/rules/house-style.md         # oder eine .md/.txt-Datei
sandbox-ai qwen --prompt "Security audit task"                 # der erste Prompt, in der Form des Agenten
sandbox-ai prompts agents                                      # welche Agenten ihren eigenen Prompt ersetzen lassen
```

- Dieselben Optionen gelten in einer **Projektdatei** (`"options": ["--instructions", "Code review"]`; eine Datei dort ist ein absoluter Pfad), in einer **Vorlage** (Preset) und als Voreinstellung: `sandbox-ai defaults set instructions "Code review"` (jeder Start ohne `--instructions`).
- Ein Start mit Agenten-Argumenten nach `--` behält sie (sie gehen vor `--prompt`). Eine angehaltene Sitzung, die fortgesetzt wird, macht mit ihrem Gespräch weiter: der erste Prompt wird nicht noch einmal gegeben.
- Eine `DATEI` wird beim Start einmal gelesen: eine reguläre Datei (kein Symlink), höchstens 64 KiB, nie an einem privaten Ort (Schlüssel, Zugänge) und nie eine Datei mit Zugängen, Tokens oder Schlüsseln (`hosts.yml` von gh, `credentials*`, `auth.json`, `.pem`, `.npmrc`, `.password-store` ...).

## Angehängt oder ersetzend

- Standardmäßig werden die Anweisungen dem eingebauten Prompt des Agenten **angehängt**, neben dem eigenen Hinweis von sandbox-ai (Netzwerkhinweis, Intro-Zeile, Schleifenschutz), dort, wo jeder Agent seine Anweisungen liest (`sandbox-ai prompts show NAME --agent AGENT` sagt, wo).
- Ein Prompt mit **ersetzt den eingebauten Prompt** (`--replaces-builtin`) nimmt den Platz des eingebauten Prompts ein, **wo der Agent einen Weg hat** (in der festgelegten Version jedes Agenten geprüft). Der eigene Hinweis von sandbox-ai wird **immer** angehängt, auch dann.

| Agent | Ersetzen | Wie |
|---|---|---|
| Claude Code | ja | `--system-prompt` |
| Codex | ja | `model_instructions_file` |
| OpenCode | ja | der `prompt` seiner Agenten build und plan |
| Qwen Code | ja | `QWEN_SYSTEM_MD` (sein Basis-System-Prompt) |
| Pi, oh-my-pi | ja | `--system-prompt` |
| Letta Code | ein neuer Agent | `--system-custom` (ein Gespräch, das mit einem früheren Agenten weitergeht, behält dessen Prompt) |
| Mistral Vibe | ja (sein System-Prompt) | ein Agentenprofil von sandbox-ai (`~/.vibe/agents/sandbox-ai.toml`, gewählt über `VIBE_DEFAULT_AGENT`), dessen `system_prompt_id` eine Prompt-Datei ist (`~/.vibe/prompts/sandbox-ai-system.md`), beide schreibgeschützt; Projektkontext, `AGENTS.md`, Skills und Werkzeugteil von Vibe kommen weiter danach, und der Hinweis von sandbox-ai bleibt der Skill `sandbox-ai-run`. Angehängt stehen die Anweisungen in diesem Skill (Vibe nennt Name und Beschreibung im System-Prompt und lädt den Text, wenn das Modell fragt); der erste Prompt ist das Positionsargument (`vibe -- TEXT`) |
| DeepSeek Harness | seine Persona | `personaPrefix` ohne den festen Einstieg; seine Hinweise zu den Werkzeugen bleiben (Text mit `{{` wird abgelehnt: DSH liest es als Variable) |
| OpenCode 2, Hermes, Goose, OpenHands, nanobot, ZCode | nein | angehängt, und der Start sagt es |

## Eigene, Vorlagen, Import und Export

- Ihre eigenen sind Dateien: `~/.config/sandbox-ai/prompts/NAME.md`, der Ordner `0700`, jede Datei `0600`. Ein kleiner Kopf (`name`, `description`, `kind`, `replace: true|false`) zwischen zwei `---`-Zeilen, dann der Text.
- `sandbox-ai prompts save NAME --kind instructions|task [--description D] [--replaces-builtin | --appends] (--text T | --file F | Standardeingabe)` (auf einem Terminal ohne eins davon öffnet sich Ihr `$EDITOR` für den Text), `edit`, `delete`, `copy NAME NEU`, `save NAME --from VORLAGE`.
- Die Vorlagen sind schreibgeschützt: kopieren Sie eine (`prompts copy "Code review" "Mein Review"`) und bearbeiten Sie die Kopie; `prompts edit` einer Vorlage bietet diese Kopie auf einem Terminal selbst an („Code review (mine)“). Ein Name, den Sie schon behalten, wird erfragt, bevor er ersetzt wird (`--force`: ungefragt).
- `prompts export NAME [DATEI] [--force]` schreibt die `.md` (eine vorhandene Datei: auf einem Terminal gefragt, `--force` ersetzt sie); `prompts import DATEI [--name N] [--force]` liest eine: streng geprüft (kein Schlüssel doppelt, kein unbekannter Schlüssel, kein Steuer- oder unsichtbares Zeichen, höchstens 64 KiB) und **nie ausgeführt**.

## In der App und in Teams

- Die Seite **Prompts** der App listet die Bibliothek (Vorlagen und Ihre eigenen): anlegen, bearbeiten, duplizieren, importieren, exportieren, löschen; Art und Schalter „ersetzen“; eine Vorschau, was jeder Agent bekommt. Der Befehl jeder Schaltfläche steht auch im Kontextmenü.
- Auf dem Board hat der Agent-Teil **Anweisungen** und **Erster Prompt** neben dem Einsatzzweck.
- In einem Team kann `--role AGENT=NAME` (und das Rollenfeld der Teams-Seite) einen gespeicherten Prompt nennen: sein Text ist die Rolle des Mitglieds.
