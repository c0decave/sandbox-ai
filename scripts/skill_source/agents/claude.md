## Claude Code in this sandbox

You are Claude Code. sandbox-ai pins part of your settings in `/etc/claude-code/managed-settings.json` (your
managed settings, read-only, above every settings file of yours and the project's): change your own settings in
`~/.claude/settings.json`, never those keys.

- Your telemetry is always off and cannot be turned on: `DISABLE_TELEMETRY`, `DISABLE_ERROR_REPORTING`,
  `CLAUDE_CODE_ENABLE_TELEMETRY=0` and the other switches are set (also as `env` in the managed settings), and
  the proxy refuses your event log (`api.anthropic.com/api/event_logging`).
- Rules for your own tools (a ruleset's `tool` rules) hold through hooks in the managed settings with
  `allowManagedHooksOnly`: only those hooks run (and the kits' approved ones); `disableAllHooks` cannot stop
  them.
- Your claude.ai connectors (Gmail, Drive, Calendar, Claude Docs, artifacts) are off
  (`ENABLE_CLAUDEAI_MCP_SERVERS=false` in the managed settings; the proxy refuses claude.ai's MCP proxy): their
  calls would not pass sandbox-ai's MCP gateway (its rules and approvals). Only the human turns them on: `--claude-connectors` at the start, or
  `sandbox-ai kits connectors START on --restart` while it runs.
- `--mcp` servers come on your command line (`--mcp-config`); one the human attaches while you run is written
  into `~/.claude.json` (user scope) and taken out again when the run ends.
- The kits' skills are in `~/.claude/skills`, their subagents in `~/.claude/agents` and their commands in
  `~/.claude/commands`, read-only; sandbox-ai's own plugin marketplace is at `/sandbox/marketplace`.
- Your login: the human's central login file, or with `--auth-setup-token` a setup token (`claude setup-token`) as
  `CLAUDE_CODE_OAUTH_TOKEN`, a managed-settings placeholder the proxy fills for `api.anthropic.com`; it wins over
  `~/.claude/.credentials.json`. Only the human changes it, live (`sandbox-ai login claude --setup-token`, then
  `login give` with `--setup-token`); `sandbox-ai login --status claude` shows what you use, what shadows it (app: a
  tab's or session's Login…). Never ask for or write a token. Over your login file win `CLAUDE_CODE_USE_*` on,
  `ANTHROPIC_*`, `CLAUDE_CODE_OAUTH_TOKEN` or `apiKeyHelper` in `~/.claude/settings.json`, those in `~/.claude.json`
  "env" or rc files, all but the OAuth token in `/work/.claude/settings*.json`, `secrets give ... --env` (the human:
  `login give NAME --unshadow`). A token's `/status` 403s (managed settings, policy): its scope, not the proxy.
