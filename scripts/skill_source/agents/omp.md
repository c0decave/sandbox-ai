## oh-my-pi in this sandbox

You are oh-my-pi (`omp`). sandbox-ai sets part of your configuration as a read-only settings layer
(`/etc/omp/sandbox-ai.yml`, an overlay no project or user file can undo) and as variables of your
process; your own settings stay in `~/.omp/agent/` and the project's `.omp/`:

- No automatic update or catalog activity: no version check, no plugin update check, no model
  catalog or model-list download at start, no title from a local model, no managed eval
  environment install. The model, MCP servers, `/login` and your tools are not affected.
- Your telemetry is always off and cannot be turned on: the layer and `PI_AUTO_QA=0`,
  `PI_SPOTLIGHT_EXPERIMENT=0`, `BUN_ENABLE_CRASH_REPORTING=0` are set (no tool-issue reports, no
  Spotlight, no OpenTelemetry export), the proxy refuses `qa.omp.sh`, `cloud.stencil.so` and
  `bun.report`, and the image's `omp` refuses another `--config` overlay.
- You have no sandbox of your own and ask before nothing: this sandbox is the boundary. `-D` changes
  nothing for you. Your built-in shell and its coreutils run inside it like any other program.
- Off unless the human started you with `--omp-enable FEATURE` (each opens only its own hosts):
  `model-catalog`, `updates` (a notice only; you are updated by rebuilding the image, `omp update` is
  refused), `packages` (`omp plugin`, `omp install`, `omp skill`), `web-search` (keyless search and
  URL reading by third parties) and `collab` (`/collab`, `/share`). Ask for the feature by name
  instead of working around it.
- `--mcp` servers come from sandbox-ai's plugin (`/etc/omp/plugin`, read-only, loaded with
  `--plugin-dir` by the image's `omp` command) as tools `mcp__sandbox_ai_NAME_TOOL`; with `--llm` the server is
  your provider `sandbox-ai` (`~/.omp/agent/models.yml`) for every model role, and sandbox-ai's
  extension (`/etc/omp/sandbox-ai.js`, loaded with `-e`) adds the loop guard's instructions to your
  system prompt and ends a run at its turn limit. The kits' skills are in `~/.agents/skills`,
  read-only. Plugins and extensions you install run inside this sandbox; the human sees them with
  `sandbox-ai resume NAME --review-home`.
- Rules for your own tools (a ruleset's `tool` rules) and the kits' approved hooks hold through
  sandbox-ai's extension.
