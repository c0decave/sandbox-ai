# The prompt library

[Deutsch](de/prompts.md) · [Guide](README.md)

Saved prompts for your agents: **instructions** the agent is told for every turn, and **tasks** it starts with. Fixed text only (no variables, no placeholders), kept per user, applied per start, project, preset or default.

- [Two kinds](#two-kinds)
- [Use them](#use-them)
- [Appended or replacing](#appended-or-replacing)
- [Your own, templates, import and export](#your-own-templates-import-and-export)
- [In the app and in teams](#in-the-app-and-in-teams)

## Two kinds

- **Instructions**: a system or extra instruction for every turn of the start. `sandbox-ai AGENT --instructions NAME|FILE`.
- **Task**: the first prompt of the start, the message the agent works on. `sandbox-ai AGENT --prompt NAME|TEXT`. A `NAME` of the library resolves; any other text stays the text, as before.
- The built-in templates (read-only): Code review, Security audit, Pentest assessment, Refactoring, Documentation, each as instructions and as a task; and Persistent assessment review (instructions: evidence-based completion - a task ledger outside the conversation, status changes only on evidence, incomplete coverage said; for any agent and model, e.g. a local GLM through `--llm`). `sandbox-ai prompts list` shows them and yours.

## Use them

```bash
sandbox-ai prompts list                                        # templates and yours
sandbox-ai claude --instructions "Code review"                 # told for every turn
sandbox-ai codex --instructions ~/rules/house-style.md         # or a .md/.txt file
sandbox-ai qwen --prompt "Security audit task"                 # the first prompt, in the agent's own form
sandbox-ai prompts agents                                      # which agents can have their own prompt replaced
```

- The same options work in a **project file** (`"options": ["--instructions", "Code review"]`; a file there is an absolute path), in a **preset**, and as your default: `sandbox-ai defaults set instructions "Code review"` (every start without `--instructions`).
- A start with agent arguments after `--` keeps them (they win over `--prompt`). A stopped session that resumes goes on with its conversation: the first prompt is not given again.
- A `FILE` is read once at the start: a regular file (no symlink), at most 64 KiB, never one in a private location (keys, logins) and never a file of logins, tokens or keys (gh's `hosts.yml`, `credentials*`, `auth.json`, `.pem`, `.npmrc`, `.password-store` ...).

## Appended or replacing

- By default the instructions are **appended** to the agent's built-in prompt, beside sandbox-ai's own note (the network note, the intro line, the loop guard), in the place each agent reads its instructions (`sandbox-ai prompts show NAME --agent AGENT` says where).
- A prompt saved with **replaces the built-in prompt** (`--replaces-builtin`) takes the built-in prompt's place **where the agent has a way** (checked in each agent's pinned release). sandbox-ai's own note is **always** appended, also then.

| Agent | Replace | How |
|---|---|---|
| Claude Code | yes | `--system-prompt` |
| Codex | yes | `model_instructions_file` |
| OpenCode | yes | the `prompt` of its build and plan agents |
| Qwen Code | yes | `QWEN_SYSTEM_MD` (its base system prompt) |
| Pi, oh-my-pi | yes | `--system-prompt` |
| Letta Code | a new agent | `--system-custom` (a conversation that goes on with an earlier agent keeps that agent's prompt) |
| Mistral Vibe | yes (its system prompt) | an agent profile of sandbox-ai's (`~/.vibe/agents/sandbox-ai.toml`, chosen by `VIBE_DEFAULT_AGENT`) whose `system_prompt_id` is a prompt file (`~/.vibe/prompts/sandbox-ai-system.md`), both read-only; Vibe's project context, `AGENTS.md`, skills and tool sections still follow, and sandbox-ai's note stays the skill `sandbox-ai-run`. Appended, the instructions are in that skill (Vibe lists its name and description in its system prompt and loads the text when the model asks); the first prompt is the positional argument (`vibe -- TEXT`) |
| DeepSeek Harness | its persona | `personaPrefix` without the fixed opener; its guidance on its tools stays (text with `{{` is refused: DSH reads it as a variable) |
| OpenCode 2, Hermes, Goose, OpenHands, nanobot, ZCode | no | appended, and the start says so |

## Your own, templates, import and export

- Yours are files: `~/.config/sandbox-ai/prompts/NAME.md`, the folder `0700` and each file `0600`. A small front matter (`name`, `description`, `kind`, `replace: true|false`) between two `---` lines, then the text.
- `sandbox-ai prompts save NAME --kind instructions|task [--description D] [--replaces-builtin | --appends] (--text T | --file F | stdin)` (on a terminal without one: your `$EDITOR` opens for the text), `edit`, `delete`, `copy NAME NEW`, `save NAME --from TEMPLATE`.
- The templates are read-only: copy one (`prompts copy "Code review" "My review"`), then edit the copy; `prompts edit` of a template offers that copy itself ("Code review (mine)") on a terminal. A name you keep already is asked about before it is replaced (`--force`: unasked).
- `prompts export NAME [FILE] [--force]` writes the `.md` (a file that is there: asked on a terminal, `--force` replaces it); `prompts import FILE [--name N] [--force]` reads one: checked strictly (no key twice, no unknown key, no control or invisible character, at most 64 KiB) and **never executed**.

## In the app and in teams

- The app's **Prompts** page lists the library (templates and yours): create, edit, duplicate, import, export, delete; the kind and the replace switch; a preview of what each agent gets. Every button's command is also on its right-click menu.
- On the Board, the Agent part has **Instructions** and **First prompt** beside the use case.
- In a team, `--role AGENT=NAME` (and the Teams page's role field) can name a saved prompt: its text is the member's role.
