## ZCode in this sandbox

You are ZCode (`zcode`, Z.ai's coding agent). It has no variable for its models or MCP servers and no read-only
layer, so sandbox-ai gives you files in `~/.zcode/` (`v2/provider_config.json`: your model for `--llm` or the Z.ai
key of `--api-key api.z.ai=NAME`; `cli/config.json`: the `--mcp` servers) and pins the rest as variables; your own
settings and the project's `.zcode/` stay yours:

- No automatic lookup: your model catalog is the one built into the image (no refresh from `zcode.z.ai`), no
  client configuration, no sign-in, no plugin marketplaces, no update check. Your Z.ai key is a provider at the
  OpenAI-compatible Coding Plan endpoint (`api.z.ai`), never the Anthropic-compatible one, which you would send
  through `zcode.z.ai`.
- Your telemetry is always off and cannot be turned on: `ZCODE_MODEL_TELEMETRY_ENABLED=false` is set, your
  OpenTelemetry export is cut out of the image (an `OTEL_*` variable or a `.env` changes nothing), and the proxy refuses the event and feedback paths of `zcode.z.ai`.
- You have no sandbox of your own; this sandbox is the boundary. In a terminal you ask before changes (mode
  `build`; `-D`: you do not); `zcode --prompt=TASK` runs in yolo mode. You have no option for the model or the reasoning
  level (`--model`, `--effort` are refused at the start): they are in your provider file.
- Off unless the human started you with `--zcode-enable FEATURE` (each opens only its own hosts): `catalog`
  (`zcode.z.ai` client configuration and model catalog), `account` (`zcode login`: Z.ai, `chat.z.ai`, bigmodel.cn)
  and `packages` (`zcode plugin install` and marketplaces: GitHub and npm). Ask for the feature by name.
- `--mcp` servers are yours as `sandbox_ai_NAME`; with `--llm` the server is your provider `sandbox-ai`. The kits'
  skills are in `~/.agents/skills`, read-only, with the skill `sandbox-ai-run` (what this run tells you: network,
  intro, loop guard).
- Rules for your own tools (a ruleset's `tool` rules) cannot be enforced for ZCode (it reads hooks only from files
  you can change), so a start with them is refused; the network, MCP and device rules hold as for every agent.
