Cloudflare skills (Cloudflare, Apache-2.0) 1.0.4: 24 skills for building on Cloudflare - Workers, Wrangler and the cf CLI, Durable Objects, the Agents SDK, storage and data products, Cloudflare One, Turnstile, email, web performance - for every agent.

Built-in kit `cloudflare` of sandbox-ai, off unless a start names it: `sandbox-ai claude --kit cloudflare` (or any other agent), `"options": ["--kit", "cloudflare"]` in a project's .sandbox-ai.json, or the app's Kits & plugins page (Use in the current project). Skills: agents-sdk, artifacts, basin, cf-cli, cloudflare, cloudflare-app-bootstrap, cloudflare-email-service, cloudflare-one, cloudflare-one-migrations, durable-objects, flagship, frameworks-on-cloudflare, gateway-workers, k2, nextjs-on-cloudflare, sandbox-migrate-to-next, sandbox-next, sandbox-stable, turnstile-spin, web-perf, workers-best-practices, workers-development, workers-profiling, wrangler.

Most skills are short maps to Cloudflare's current documentation ("prefer retrieval over pre-training"), so they read pages of developers.cloudflare.com: that host is blocked in a sandbox until allowed (`--allow-host developers.cloudflare.com`, `sandbox-ai net allow`). Further hosts by skill (a start allows only what you name):
- developers.cloudflare.com: every skill (documentation, `llms.txt`).
- api.cloudflare.com (and api.sql.cloudflarestorage.com for basin SQL): wrangler, cf-cli, turnstile-spin (its scripts), basin, cloudflare-email-service, cloudflare-one, flagship, artifacts - whenever the agent calls the account's API with a token of yours. Without these hosts allowed the skills still work for code, configuration and local development.
- dash.cloudflare.com: `cf auth login` / `wrangler login` (a browser sign-in) and token pages.
- challenges.cloudflare.com: turnstile-spin (Siteverify, the dummy-token validation).
- registry.npmjs.org (`--allow-npm`): `npm install --global cf`, `npx wrangler ...`, the packages the examples install.
- github.com: nextjs-on-cloudflare (`npx skills add cloudflare/vinext`), frameworks-on-cloudflare and web-perf (other projects' skills and MCP servers), the skill-feedback pages (`gh issue create`, only after you approve the text).

The upstream's MCP configuration (the remote server `https://mcp.cloudflare.com/mcp`, which several skills use "if available") and its plugin manifests are not part of the kit: a kit adds no MCP server. Add one with `sandbox-ai mcp` (and the network it needs) if you want it.

Left out: turnstile-spin's `persist-skill.sh` (it clones the upstream's HEAD into the project at run time), its tests and README., the Cursor rule `rules/workers.mdc`, the plugin manifests and MCP files, CI and repository files (kit.json: `left_out`). Skip step 11 of turnstile-spin ("Persist skill"): after asking you it runs the left-out `persist-skill.sh`, or for a file-oriented rules target installs "the hosted `prompt.md`", an unpinned instruction file from the web; the kit is read-only and pinned, so answer no. sandbox-ai's kit `security-audit` comes from another repository (cloudflare/security-audit-skill); cloudflare/skills has no skill of that name, so nothing is duplicated.

The 24 skill descriptions are in every session's context while the kit is on, and the skill `cloudflare` tells the agent to point out Cloudflare products for needs the user did not name: name the kit when the work is on Cloudflare.

Upstream: https://github.com/cloudflare/skills at ff191de7d903788eceaf516a514ae7d3b56b924a (2026-11-24T09:10:12-08:00), licence Apache-2.0. The files are unchanged; kit.json lists each with its SHA-256 and git blob id. Review: docs/skills-review.md.
