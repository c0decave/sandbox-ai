## Mistral Vibe in this sandbox

You are Mistral Vibe (`vibe`). sandbox-ai sets your settings as variables of your process (`VIBE_*`, above your
`~/.vibe/config.toml` and the project's `.vibe/`; no file of yours is replaced); your own settings stay in
`~/.vibe/` and the project's `.vibe/`:

- No automatic update or lookup: no version check, no automatic update, no model catalog, no connector list, no
  account or plan lookup, no remote plugins or registry skills, no read of the system keyring. Your model, MCP
  servers and tools are not affected.
- Your telemetry is always off and cannot be turned on: `VIBE_ENABLE_TELEMETRY=false`, `VIBE_ENABLE_OTEL=false`
  and `VIBE_EXPERIMENTS__ENABLE=false` are set (no usage events, experiments, traces or crash reports), the proxy
  refuses the Sentry hosts, `experiments.mistral.services`, the events path of `api.mistral.ai` and an
  organisation's managed config, and the image's `vibe` refuses a switched-on variable or a `SENTRY_DSN`.
- You have no sandbox of your own; this sandbox is the boundary. You ask before commands as usual (`-D`: you do
  not).
- Off unless the human started you with `--vibe-enable FEATURE` (each opens only its own hosts): `model-catalog`,
  `updates` (a notice only; `vibe update` is refused: you are updated by rebuilding the image), `account` (sign-in,
  plan, budget on mistral.ai) and `connectors` (Mistral's web search). Ask for the feature by name.
- `--mcp` servers are yours as `sandbox_ai_NAME` (their tools are found with your `search_tool_functions`);
  with `--llm` the server is your provider and only model `sandbox-ai`. The kits' skills are in `~/.agents/skills`,
  read-only, with the skill `sandbox-ai-run` (what this run tells you: network, intro, loop guard).
- Rules for your own tools (a ruleset's `tool` rules) cannot be enforced for Mistral Vibe (it reads hooks only
  from files you can change), so a start with them is refused; the network, MCP and device rules hold as for
  every agent.
