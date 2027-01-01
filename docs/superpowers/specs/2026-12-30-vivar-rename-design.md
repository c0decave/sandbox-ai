# sandbox-ai becomes Vivar in 0.3.0: inventory, rules, migration, update redirect (design, 2026-12-30)

## Intent
User 2026-12-30: "daran denken und alles vorbereiten, dass wir 0.3.0 auf vivar switchen". The user has already decided
(memory name-vivar, 2026-12-26/28), and these decisions are binding:
- Vivar gets its own GitHub repo `c0decave/vivar`. It is reserved and private now and goes public with 0.3.0. The
  `sandbox-ai` repo points there: a README notice, and its releases and update channel lead to vivar.
- The PyPI name `vivar` is reserved. 0.0.1 is an alias package that depends on `sandbox-ai-app` and runs
  `sandbox_ai.cli:main` as `vivar`. Its source is `projects/vivar` and its branch is `vivar/main` in the main repo.
  Pushes go through `refs/heads/vivar/main`.
- The data folders move **once**, at vivar's first start. Running sessions are stopped cleanly first, a link stays at
  the old path, nothing is lost, and there is a way back.
- `sandbox-ai` stays a **permanent** alias command.
- The last sandbox-ai 0.2.x release knows vivar as its update source, so the normal app/CLI update brings vivar 0.3.0,
  signed and checked.
- The logo "[ai]" stays.

This document covers research and the plan only. Nothing has been renamed and nothing pushed.

## Summary of the approach
1. **Split every occurrence of the name into three classes.** *Brand* is what a human reads: help, messages, UI,
   docs, titles and package file names. It is renamed. *Interface* is what other programs, other versions, other
   hosts or an agent's memory depend on: commands, env vars, folders, labels, markers, protocol tokens. It is renamed
   with the old name kept working, or kept forever. *Internal* is what nobody sees: Python package names, image names,
   signing namespaces, keyring service names. It is kept forever, and renaming it is never worth the risk.
2. **One naming module first, while still on 0.2.x.** `sandbox/naming.py` holds the product name, the command names,
   an env helper that reads `VIVAR_X` and falls back to `SANDBOX_AI_X`, and a folder resolver. Every hard-coded path
   join moves onto it, with no change in behaviour. 0.3.0 then flips one switch instead of 300 call sites.
3. **Rename the data folders in place, and never copy.** `rename(2)` is used within the same parent. An atomic
   symlink is left at the old path. A journal outside both trees makes a crash resumable and the move undoable.
4. **Redirect updates with a signed `MOVED` record.** The record is published in the old source's latest release and
   followed by bridge-capable 0.2.x code. The vivar releases are checked against the **same trusted keys**, and
   nothing new is trusted because of the record.
5. **A guard test lists every identifier that must never change.** The rename codemod cannot touch it by accident.

---

## 1. Inventory

The counts cover tracked files in the work/0.2.90 worktree (5,354 files). The app lives inside this repo, in
`projects/sandbox-ai-app`. The MCP catalog and `projects/vivar` are counted separately.

| Pattern (case-sensitive) | Hits | Files |
|---|---|---|
| `sandbox-ai` | 53,693 | 3,043 |
| `sandbox_ai` (Python names, module aliases) | 4,811 | 1,274 |
| `SANDBOX_AI_` (200 distinct variables) | 4,249 | 1,046 |
| `sandbox-ai-app` / `sandbox_ai_app` | 893 / 3,200 | 253 / 889 |
| `SandboxAI` (the app's backend class and similar) | 1,162 | 449 |

Where `sandbox-ai` is found: projects/sandbox-ai-app 17,258 (961 files, 5,605 of them in 32 translation files);
tests 10,699 (970); docs/guide 4,993 (38); sandbox/builtin (skills, kits) 2,597 (292); sandbox/web 1,840 (8, 1,188 of
them in the web's lang/ and help.json); docs/releases 1,772 (64); docs/reviews 945; scripts 643 (52); sandbox/presets
624 (112). The MCP catalog repo has 2,454 hits in 331 files (244 in catalog.json). projects/vivar has 5 files.

### 1.1 Commands, wrappers, entry points
- Commands: `sandbox-ai` (tree root, `./sandbox-ai`:1-10 runs `sandbox/launcher/main.py`), `sandbox-ai-app`
  (`./sandbox-ai-app`), and `sandbox-ai-update` (install.sh links it to `DATA/current/install.sh`, install.sh:958).
  The single commands of before 0.1.92 (`OLD_COMMANDS`, install.sh:14) are a precedent: their links are removed at
  every install.
- `sandbox/path_order.py`:17 `COMMANDS = ("sandbox-ai", "sandbox-ai-update", "sandbox-ai-app")`.
- pyproject.toml: `[project.scripts] sandbox-ai = "sandbox_ai.cli:main"`, `sandbox-ai-app =
  "sandbox_ai_app.launch:main"`. The package-dir maps `sandbox_ai` to `sandbox/` and `sandbox_ai_app` to
  `projects/sandbox-ai-app/sandbox_ai_app`.
- The AppImage `packaging/AppRun`:2-6 runs as the CLI when it is called by the name `sandbox-ai` (argv0 dispatch).
  Its tree is `usr/lib/sandbox-ai/`.
- pyz: `scripts/make_pyz.py` SHEBANG names `sandbox-ai.pyz`. `scripts/dist_boot.py` extracts to
  `~/.cache/sandbox-ai/<kind>/<version>-<digest>/` and writes `.sandbox-ai-extract.json`.
- argparse `prog="sandbox-ai ..."` appears 81 times. Message prefixes `"sandbox-ai[ sub]: "` appear 996 times. The
  launcher still prints `agent-sandbox:`, left over from the previous rename. `main.py`:447 `SAID_LABEL` parses both.

### 1.2 Python packages and distributions
- PyPI `sandbox-ai-app` is the real distribution (`release_assets.PYPI_NAME`). Wheel:
  `sandbox_ai_app-X.Y.Z-py3-none-any.whl`. Import packages: `sandbox_ai` and `sandbox_ai_app`.
- Modules load each other by path under `sys.modules` aliases `sandbox_ai_<name>` (546 alias strings, e.g.
  package_update.py `load()`).
- PyPI `vivar` 0.0.1 (`projects/vivar/pyproject.toml`): `dependencies = ["sandbox-ai-app"]`, `vivar = "vivar:main"`.
  Its Source URL still points at the sandbox-ai repo.
- Trusted publishing: `.github/workflows/release.yml`:359 is tied to PyPI project sandbox-ai-app, repository
  `c0decave/sandbox-ai`, workflow release.yml, environment `pypi`.

### 1.3 Environment variables
There are 200 distinct `SANDBOX_AI_*` variables. The most used are RUN (1,071 hits), HOME (932), SECRETS (285), DEBUG,
TOKEN, SECRETS_PLAIN, NO_AUTO_BUILD, SOURCE, SERVICES, APP_TAB, TERMINAL_FILTER, VIA_HOST and NOTES. They fall into
four groups:
- **User-facing settings**, e.g. `SANDBOX_AI_HOME`, `_SOURCE`, `_TOKEN`, `_DEBUG`, `_SECRETS_PLAIN`, `_NO_PACKAGES`
  and `_APP_LANGUAGE`.
- **Set inside the sandbox for the agent**: `SANDBOX_AI_RUN`, `_SERVICES`, `_BROWSER`, `_BROWSER_CDP`,
  `_BROWSER_CONTROL`, `_CAIRN` and `_ARTEX`. They show up in this very sandbox, and the skill names them
  (SKILL.md:54-88: `sandbox-ai net allow $SANDBOX_AI_RUN ...`).
- **Sent to remote hosts**: `hosts.py`:662-665 `REMOTE_ENV` = `SANDBOX_AI_APP_TAB`, `_VIA_HOST`, `_NOTES`,
  `_TERMINAL_FILTER`. An older host only knows these names.
- **Internal handoff between processes of one version, and test clocks**: `_UPDATE_NOW`, `_SCHEDULE_NOW`,
  `_SUPERVISOR_LOG` and others.

### 1.4 XDG folders and the files under them
- Paths are not built in one place. There are 232 path joins `/ "sandbox-ai"` in 101 CLI modules and 53 in 38 app
  modules. Examples: configio.py:76, checkpoints.py:221, kits.py:163/167, secret_store.py:170/767, hosts.py:139/345,
  completion.py:244/1337, statedirs.py (docstring map), app backend_04_helpers.py:1677. The literal
  `~/.config/sandbox-ai` appears 620 times in 244 files, `.local/state/sandbox-ai` 396/180, `.local/share/sandbox-ai`
  350/149, and `.cache/sandbox-ai` 40/25 (docs and help included).
- **config** `~/.config/sandbox-ai/`: defaults.json, hosts.json, approved.json, identities.json, git-logins.json,
  mcp.json, dns-lists.json, trusted-hooks.json, images/, vpn/*.ovpn, app/settings.json and app/state.json,
  release.json (the maintainer's).
- **state** `~/.local/state/sandbox-ai/`: sessions/ID/ (kept HOMEs, session.json), logs/PROJECT-HASH/, mcp/,
  history/, checkpoints/, canaries/, bridges/, approvals-watchers/, hide/, images/, launcher.log, app.log and the
  app's instance socket fallback.
- **data** `~/.local/share/sandbox-ai/`: **install.sh's tree lives here**: versions/X, `current -> versions/X`
  (relative link, install.sh:1532), app-env/ (a venv with absolute paths), release-state.json, update-pending/,
  osv-malicious*. Also here: secrets/ (encrypted files), kits, endpoints/, dns-lists/, burp/, MCP root filesystems,
  the toolchain store, videos and (planned) image archives. Some of these are many GiB.
- **cache** `~/.cache/sandbox-ai/`: the pyz/AppImage extracted trees (currently running code), update-previous (the
  rollback copy of a package), completion parser cache, hosts-status.json, build-hashes.json (images.py), `run/`
  socket fallback.
- **runtime** `$XDG_RUNTIME_DIR/sandbox-ai/`: SSH control masters (ssh/, fwd/), approvals-watchers, the secrets
  unlock agent's socket. On macOS this is `~/Library/Caches/sandbox-ai/{ssh,fwd,secrets}` (hosts.py:310-360,
  secret_store.py:1399-1455). Socket paths are length-limited (104 bytes on macOS).
- Sibling folders: `~/.local/state/sandbox-ai-release` (release.py `state_dir`, the maintainer's) and
  `~/.cache/sandbox-ai-helper.lock` (agent_mcp.py:36, in the sandbox).
- **System**: `/usr/local/lib/sandbox-ai` (install.sh:228, 102 hits), `/etc/sandbox-ai/policy.json` (58 hits,
  approvals_01:115, install.sh:35), `/etc/sandbox-ai/rules.json`, `/etc/udev/rules.d/70-sandbox-ai*.rules`
  (launcher_03:2253).
- **In the user's projects**: `.sandbox-ai.json` (50 hits, a trusted project file, trusted by content hash).
  **In the agent's HOME**: `.sandbox-ai/` (state_classes.py:91, hosts_02:32).
- **Inside the sandbox**: `/sandbox/session/...` (no name in it), `/opt/sandbox-ai/...` (baked into images), helper
  `sandbox-ai-privacy-check` (launcher_05:2319, in `/sandbox/session/bin`), and the `/etc/claude-code/CLAUDE.md` and
  INTRO.md texts ("Written by sandbox-ai").

### 1.5 Podman
- Label keys (all `sandbox-ai.*`): `.run` and `.session` (agent_sandbox.py:651-652, liveness.py:68-69,
  mcp_link.py:45), `.service` (service_state.py:21), `.user-image` (services.py:90), `.agent-version`,
  `.extension-hash`, `.base-id`, `.extension`, `.build-hash` (images.py:109-116, artex.py:88), `.role` and `.base`
  (in every `Containerfile.*` LABEL), `.service-volume*`, `.vpn-profile`/`-owner`, `.mcp.signed`/`.commit`/`.built`,
  `.torbrowser-version`, `.team-agents`, `.ssh-key`, `.schedule`, `.update`, `.cairn-commit`, `.artex-commit`. There
  are about 30 keys.
- Images: agents `localhost/<agent>-sandbox` (claude, codex, ... and team; no product name in them). Infrastructure:
  `localhost/sandbox-ai-{vpn,tor,torbrowser,browser,ssh,artex,cairn}`, `localhost/sandbox-ai-mcp-*`,
  `localhost/sandbox-ai-image-*`. Catalog MCP images: `ghcr.io/c0decave/sandbox-ai-mcp-<name>`, digest-pinned.
- Containers and pods: pods `agent-<run>` with `<name>-agent`; `sandbox-ai-svc-<key>_<service>` (services);
  `sandbox-ai-cairn-<run>` (cairn.py:356); `sandbox-ai-mcp-<name>-<digest>` (launcher_03:1728);
  `sandbox-ai-helper-<agent>` (agent_mcp.py:317, also the MCP server name the agent sees).
- npm package names baked into images: `sandbox-ai-dsh` and `sandbox-ai-letta` (Containerfile.dsh:51, .letta:54) and
  `sandbox-ai-telemetry-off.pth`.
- **Image build hash**: `images.build_hash` (images.py:1948) hashes the Containerfile text and every file it COPYs.
  **Any text change there makes every user rebuild every image.**

### 1.6 systemd and launchd
- systemd user units: `sandbox-ai-update.{timer,service}` (updates.py:107), `sandbox-ai-schedule.{timer,service}`
  (schedule.py:112). Marker line: `# Written by sandbox-ai schedule enable; ...` (schedule.py:1727). ExecStart holds
  the absolute command path.
- Transient units: `sandbox-ai-supervisor-<run>.scope` (endcause.py:474; regex `SUPERVISOR_UNIT`, also in liveness).
- launchd: `ai.sandbox-ai.schedule` and `ai.sandbox-ai.update` (schedule.py:113), and the app's login item
  `org.sandbox-ai.app` (app backend_04_helpers.py:1248, `~/Library/LaunchAgents/org.sandbox-ai.app.plist`).
- The storage design of the same day plans a daily cleanup timer. It should get its name from naming.py.

### 1.7 The desktop app
- `app.setApplicationName("sandbox-ai")` (main.py:240); window title `sandbox-ai {version}` (ui_window.py:91).
  argv0/WM_CLASS is `sandbox-ai-app` (main.py:218).
- Single instance: a socket in `$XDG_RUNTIME_DIR`, else `~/.local/state/sandbox-ai` (single_instance.py:6-55). A
  different name would let an old and a new app run side by side.
- Settings are JSON, not QSettings: `~/.config/sandbox-ai/app/settings.json` (backend_04_helpers.py:1677) and
  state.json. The setting `sandbox_ai_home` and `$SANDBOX_AI_HOME` choose the CLI tree (backend.py:216-276). The CLI
  is found through `which("sandbox-ai")` and `import sandbox_ai`.
- Desktop file `packaging/sandbox-ai.desktop` (Name, Icon=sandbox-ai, Exec=sandbox-ai-app). install.sh:1166 writes
  one with an absolute Icon path into DATA/current.
- macOS `packaging/Info.plist.in`: CFBundleIdentifier `io.github.c0decave.sandbox-ai`, CFBundleName/DisplayName
  `sandbox-ai`, executable `sandbox-ai-app`, icon `sandbox-ai`. The bundle is `/Applications/sandbox-ai.app`, and
  its pyc are compiled for that path (build_macos_app.sh:144). It has an ad-hoc signature only (macos-sign.sh).
- Package files: `sandbox-ai-{x86_64,aarch64}.AppImage`, `sandbox-ai-{arm64,x86_64}.dmg` (release_assets.py:44-50).
  `package_update.APP_NAME = "sandbox-ai.app"`.
- Intro and wordmark: `intro.py`:33 `WORDMARK = ("sandbox", "-ai")`, with outlines in intro_wordmark.py (Space
  Grotesk Bold glyphs for exactly these letters) and a teal "-ai". The "[ai]" mark is in intro.py:129/448,
  theme.py:1452 and icons/app.svg.
- Translations are **keyed by the English text** (i18n.py; texts/en_de_*.py; lang/{pl,fi}_*.py). Every English
  string that changes must change its key in every language file at the same moment. 5,605 hits.
- Fix-command protocol: the CLI emits fix commands as argv lists that start with `"sandbox-ai"` (184 literal arrays).
  The app runs them only when `command[0] == "sandbox-ai"` (backend_04_helpers.py:1980, doctor_view.py:146/566,
  bundle_dialogs.py:507). There are 38 such parse sites in 28 files: live_fixes.py:241 strips `"sandbox-ai "`,
  canary_pause.py:37 and backend_04_helpers.py:216 use regexes on `sandbox-ai hosts ...`, and
  hosts_02_install_cli.py:1655 and fixes.py:769 do the same.

### 1.8 Web UI
- `<title>sandbox-ai</title>` (sandbox/web/index.html:7).
- Cookie `__Host-sandbox-ai` (webui_01_users_pages_checks.py:116).
- localStorage keys `sandbox-ai-{theme,host,notify,starts-every,font-ui,font-reading,font-mono,session,version,...}`
  (about 25 keys, app.js:8 onwards).
- Headers `x-sandbox-ai-{mode,pane,part,parts,app-files}`.
- User-Agent `sandbox-ai/<v>`, `sandbox-ai-update`, `sandbox-ai-mcp-http/<v>`, `sandbox-ai-oauth/1` and similar.

### 1.9 What is delivered to agents
- Skill `sandbox-ai`: 15 generated copies in `sandbox/builtin/<agent>/skills/sandbox-ai/SKILL.md`, made by
  `scripts/gen_skills.py` from `scripts/skill_source/`. `name: sandbox-ai`; the description says "sandbox-ai sandbox".
  It is the skill this agent was given. The user's memory also refers to it ("sandbox-ai skill must match the
  product").
- Claude marketplace `"name": "sandbox-ai"` (sandbox/marketplace/.claude-plugin/marketplace.json). Plugin IDs
  `<plugin>@sandbox-ai` are stored in agents' persisted settings.
- MCP helper server `sandbox-ai-helper-<agent>`. Agents' permission allow-lists name its tools.
- Placeholders `sandbox-ai-api-key-placeholder-*` and `sandbox-ai-llm-key-placeholder`: the proxy swaps them on the
  wire, and they may be persisted in agent configs.
- Canary note `# sandbox-ai canary ({run}): ...` (canary.py:83), written into workspaces' git excludes and found
  again by this text. Shell markers `# >>> sandbox-ai >>>` (PATH block), `# >>> sandbox-ai completion >>>` and
  `# >>> sandbox-ai bench NAME >>>`.

### 1.10 MCP catalog (repo c0decave/sandbox-ai-mcp)
- URLs used by every installed client: `raw.githubusercontent.com/c0decave/sandbox-ai-mcp/main/catalog.json`
  (mcp.py:301), `.../toolchains.json` (toolchains.py:86), rootfs releases (catalog scripts/rootfs.py:26), and the
  **OAuth client-ID metadata URL** `.../docs/oauth/mcp-client.json` (mcp_oauth.py:53; client_uri is the sandbox-ai
  repo, mcp_oauth.py:60/278).
- Images `ghcr.io/c0decave/sandbox-ai-mcp-*` (catalog scripts endpoint_files.py:26, ci_results.py:28), digest-pinned
  in catalog.json and digests.json.
- Signing: `sandbox/mcp-signers`, namespace `sandbox-ai-mcp` (mcp_02_mounts_images_catalog.py:311,
  sign_catalog.py/sign_toolchains.py). Schemas `sandbox-ai-mcp-fixtures` and `sandbox-ai-mcp-maven-central`.
  `LOCAL_CATALOGS = {"mcp": "sandbox-ai-mcp", ...}` (mcp.py:300); install.sh:849 and hosts_02:67 expect
  `projects/sandbox-ai-mcp` in the tree.

### 1.11 Update channel and releases
- Source: `DEFAULT_SOURCE = "https://github.com/c0decave/sandbox-ai"` in install.sh:10, updates.py:80, app videos.py:48,
  release_check.py:54 and release_notes.py:16. It is also the **listed default** of `update_source` in
  defaults_cmd.py:178. `update mode --source` stores whatever is given (updates.py:834). Precedence: `update_source`,
  then `SANDBOX_AI_SOURCE`, then the default (updates.py:276). The app's first start installs
  `.../sandbox-ai/releases/latest/download/install.sh` (first_start.py:22). hosts.py:134 has an INSTALL_HINT, and
  ui_window_chrome.py:34 links the README.
- The lookup: GitHub `api.github.com/repos/O/R/releases/{tags/vX,latest}`, with Gitea `.../releases?limit=20` as the
  fallback (install.sh:585-617, package_update.py:438-475).
- Signatures: `sandbox/release-signers` (ssh-keygen allowed-signers format), principal `release@sandbox-ai`,
  namespace `sandbox-ai-release` (release_keys.py:17-22, install.sh:271-272). `SHA256SUMS.sig` covers SHA256SUMS. A
  release is checked against the keys of the tree **installed now**, and the new tree's keys count from the next
  update on.
- Asset names (release_assets.py:3-50): `sandbox-ai-bundle-X.tar.gz`, `sandbox_ai_app-X-py3-none-any.whl` and sdist,
  `install.sh`, `sandbox-ai.pyz`, the AppImages and dmgs, `sandbox-ai-videos.tar`, `SHA256SUMS(.sig)`. install.sh
  carries its own copy of the bundle regex.
- Apply path: updates.py:426-957 runs **the installed tree's own install.sh** `--fetch`, then `--from BUNDLE
  --verify`. install.sh unpacks into `DATA/versions/X` and checks `sandbox/agent_sandbox.py`. It links the app only
  when `DATA/current/projects/sandbox-ai-app/sandbox_ai_app/__main__.py` exists (install.sh:974-975). Packages
  (package_update.py) **replace the file they were started from**: the pyz, the AppImage, `sandbox-ai.app` from the
  dmg, or pip installing the wheel.
- OSV dumps: release tag `osv-malicious` in the same source (release.py:63). Every installation's daily
  `packages_sync` reads it.
- Maintainer tooling: release.py DEFAULTS `github_repo c0decave/sandbox-ai` (:66-67), config
  `~/.config/sandbox-ai/release.json`, `privacy_check ["sandbox-ai","privacy-check"]`. publish_release.py talks to
  the GitHub and Gitea APIs. publish_osv.py.
- CI: `.github/workflows/{ci,e2e,release}.yml` (`./sandbox-ai build ...`, `dist/sandbox-ai.pyz`,
  `packages/sandbox-ai-*.AppImage`, PyPI trusted publishing). There are no Gitea workflows.

### 1.12 Remote hosts
- A host runs `"$HOME/.local/bin/sandbox-ai"` if it exists, else `sandbox-ai` on PATH, else the entry's `--command`
  (hosts.py:641-727, OWN_COMMAND). A chosen installation runs through `EXECUTABLE =
  r"/[^\0\n\r]{1,400}/current/sandbox-ai"` (hosts.py:649).
- The version comes from `sandbox-ai version --verbose`. The first line must start with `"sandbox-ai "`, and other
  lines are read by their prefix (`installed in:`, `package:`, `update mode:` ...; hosts.py:1719-1745).
- `hosts install`/`update` sends this tree, or only install.sh, and the host installs with install.sh into
  `~/.local/share/sandbox-ai` or `PREFIX/lib/sandbox-ai` (hosts_02:1-10).
- Remote env names: see 1.3. The CLI and app parse `sandbox-ai hosts run NAME -- ...` hint texts (1.7).

### 1.13 Docs
README(_DE) (12 each), QUICKSTART (81), RELEASING (85), SANDBOX, INTEGRATIONS, PROXMOX_LXC, docs/guide (20 pages plus
de/, 4,993 hits), docs/releases (historic, 64 files), docs/video (scripts and voice texts that *say* "sandbox-ai"),
screenshots, help.json and the app's help sections. Completions: `bash-completion/completions/sandbox-ai`,
`zsh/site-functions/_sandbox-ai`, `fish/completions/sandbox-ai.fish` (completion.py:1337-1339). Bash-completion
loads by command name, so `vivar` needs its own file.

---

## 2. Rules per kind

**R** = rename. **R+A** = rename, and the old name keeps working (alias or fallback). **K** = keep forever (internal or
contract). **K→R** = keep in 0.3.0, rename later or never.

| Kind | Rule | Compatibility path | Risk if wrong |
|---|---|---|---|
| Command `sandbox-ai` | R+A | `vivar` is primary. `sandbox-ai` is a permanent alias, a second script/link with identical behaviour. Called as `sandbox-ai`, `--version` and `version --verbose` print the **same first line as today** (`sandbox-ai X.Y.Z`), because 0.2.x clients parse that line on remote hosts. Called as `vivar`, they print `vivar X.Y.Z`. New clients accept both | Old apps lose the version of a vivar host and offer "install" again |
| `sandbox-ai-app`, `sandbox-ai-update` | R+A | `vivar-app` and `vivar-update` are added; the old links stay. path_order checks both | |
| Tree script `DATA/current/sandbox-ai` | K | It stays in every tree, because old clients use the EXECUTABLE regex `/current/sandbox-ai`. `current/vivar` is added | Old clients cannot update or uninstall a vivar host |
| Tree layout `sandbox/agent_sandbox.py`, `projects/sandbox-ai-app/...`, `projects/sandbox-ai-mcp` | K (0.3.0) | Old install.sh files (the bridge's and remote hosts') check exactly these paths | The bridge install.sh refuses the vivar tree or silently skips the app |
| Python import packages `sandbox_ai`, `sandbox_ai_app`, module aliases | K | No user sees them. The `vivar` package is a thin shim | Moving files between pip distributions deletes them (see Q2) |
| PyPI distribution | `vivar` is the public name; `sandbox-ai-app` stays the files' owner (Q2) | `vivar==X` depends on `sandbox-ai-app==X` and declares `vivar` and `vivar-app`. Both are published in lockstep | |
| Env vars | R+A | `naming.env("HOME")` reads `VIVAR_HOME`, then `SANDBOX_AI_HOME`. If both are set and differ, VIVAR_ wins, with a `--debug` note. **Writes**: into the sandbox both names, because agents' memory and the skill name `$SANDBOX_AI_RUN`. To remote hosts only the old names until the host is known to be ≥ 0.3.0. To children of the same version both | A security switch (`SECRETS_PLAIN`, `HOST_LOOPBACK`) read under one name only would silently stop working |
| config/state/data folders | R, moved once | Section 3: rename plus a link at the old path. The resolver reads the old layout while not yet migrated | Data loss or split brain |
| cache folder | R, not moved | vivar writes `~/.cache/vivar`. The old cache is read for `update-previous` (rollback) only, and gc removes old extracts later (cleanup-old-data rule) | The old pyz rollback copy is lost |
| runtime and control folders (`$XDG_RUNTIME_DIR/sandbox-ai`, `~/Library/Caches/sandbox-ai`) | K→R | Ephemeral, invisible and socket-length sensitive. In 0.3.0 the old names stay. Renaming later needs a lookup in both, because of the unlock agent and live SSH masters | The secrets look locked, SSH masters are orphaned |
| `.sandbox-ai.json` in projects, `.sandbox-ai/` in agent HOME | K | They are in users' git repos and trusted by hash. `.vivar.json` may come later; then both present at once is an error, never a silent pick | Trust lost, settings silently ignored |
| `/etc/sandbox-ai/policy.json`, `rules.json` | R+A | vivar reads `/etc/vivar/...` **and** `/etc/sandbox-ai/...`; both present means the strictest of both. They are never moved (root's files) | **An admin policy silently ignored after the rename**: a security regression |
| `/usr/local/lib/sandbox-ai` (system install) | R+A | Only `sudo vivar update` or `install.sh --system` changes it: it moves to `PREFIX/lib/vivar` with a link at the old path, plus `/usr/local/bin/{vivar,sandbox-ai}` | A user-level first start must never try this |
| udev rule `70-sandbox-ai*.rules` | K | Root's file. New hints may name `70-vivar-*`; both are recognised | |
| Podman labels `sandbox-ai.*` | K | Every existing container, pod, volume and image carries them. A dual label is not needed | Kept sessions, volumes and MCP servers become invisible to list, stop and gc |
| Image names `localhost/*-sandbox`, `localhost/sandbox-ai-*` | K | A rename means every user rebuilds, with disks around 99 % full | Hours of rebuild and GiBs |
| Containerfiles and files they COPY | **K, the codemod must exclude them** | Their bytes are in `build_hash` | Every image of every user is "outdated" |
| ghcr `sandbox-ai-mcp-*`, catalog repo name, MCP signing namespace | K (K→R at most for the repo, much later) | URLs are baked into every installed client. The OAuth client-ID URL is registered at servers | All MCP OAuth logins need consent again; catalog fetch breaks |
| Release signing principal and namespace | K | Signatures must verify under every installed `release-signers`. These strings are never shown | Updates refused as unsigned |
| Keyring service `sandbox-ai` (Secret Service attribute, macOS Keychain service) | K | Moving means reading and writing every secret, with prompts and possible loss | Secrets "gone" |
| Fix-command protocol `["sandbox-ai", ...]` | K as the wire token; shown as `vivar` | The app accepts `command[0] in {"sandbox-ai", "vivar"}` and runs its own backend. The CLI keeps emitting `"sandbox-ai"` in JSON, because older apps and remote hosts expect it; text shown to humans says `vivar` | Older apps refuse fixes from a vivar host |
| Message prefixes `sandbox-ai[ sub]: ` | R+A | `SAID_LABEL` and app parsers accept `sandbox-ai`, `vivar` and `agent-sandbox` | Warnings and errors not shown as such (messages-short rule) |
| systemd timers and launchd labels | R in the migration | The migration rewrites them anyway, because ExecStart holds the absolute path. It disables the old ones and writes and enables `vivar-update`/`vivar-schedule` and `ai.vivar.*`. uninstall knows both | Two timers both run `update --scheduled` |
| Supervisor scope `sandbox-ai-supervisor-<run>.scope` | K→R | Transient. Keep it in 0.3.0; if renamed later, the `SUPERVISOR_UNIT` regex accepts both | End cause not found for resumed old runs |
| Markers (PATH block, completion, bench, canary exclude note, unit marker) | R+A | Old markers are recognised forever, for removing and replacing. New ones are written as vivar. When the PATH block is rewritten, the old block is replaced, not duplicated | Leftover canary lines in workspaces; duplicate PATH blocks |
| Skill `sandbox-ai` | R | Delivered as `vivar`, with the description starting "Vivar (formerly sandbox-ai)" so it triggers on both names. The delivery removes the old-named copy it put into a kept HOME | Two skills, double context, or none |
| Claude marketplace name, MCP helper name, key placeholders, `/opt/sandbox-ai`, `sandbox-ai-privacy-check` | K | Persisted in agent homes and memory. Add a `vivar-privacy-check` alias in the session bin | Enabled plugins and allowed tools disappear; proxy key swap fails |
| App name, window titles, desktop file, icon name | R | The new `vivar.desktop`. The old desktop file is removed by the migration (install.sh writes it) | |
| App single-instance socket | K (name) | A vivar app must find a running 0.2.x app and ask it to quit (the protocol exists) | Two apps at once |
| App settings files | R, moved with config | | |
| macOS bundle | R: `/Applications/Vivar.app`, id `io.github.c0decave.vivar` (Q6) | The updater installs Vivar.app, moves `sandbox-ai.app` to the Trash (the way back), and rewrites the login item | The Dock item is lost; it is ad-hoc signed already, so permissions are asked again anyway |
| Package file names (AppImage, dmg, pyz, bundle, videos) | R from 0.3.0 | `release_assets` knows the names **per version** (`< 0.3.0` old, `≥ 0.3.0` new). A self-updating AppImage or pyz keeps the path it was started from (users' links and menus keep working) | |
| Web title, localStorage keys | R | app.js copies each old key once if the new one is missing | Theme and host choice reset |
| Cookie `__Host-sandbox-ai` | K | Invisible. Renaming would log everyone out once | |
| HTTP headers, User-Agents | K / R | Headers are a contract between app and web (K). UAs may be renamed (R) | |
| Docs, help, translations | R | One codemod renames keys and values together; the existing "no missing key" tests are the gate. Historic release notes stay as they are | Untranslated UI |
| Wordmark | R: "Vivar" glyphs regenerated; "[ai]" mark unchanged (Q7) | | |
| Videos | R, re-recorded (Q9) | Until then the old videos stay valid content | |
| GitHub repo | `c0decave/vivar` new; `c0decave/sandbox-ai` keeps the bridge plus a README notice | Section 4 | |
| Gitea (local) | A new `vivar` repo beside `sandbox-ai` (Q4) | The same MOVED record there | |

### The codemod and the keep-list guard
- Brand text is renamed by one script (`scripts/rename_vivar.py`) over an explicit include set. The **excluded**
  set:
  - the tokens marked K above;
  - Containerfiles, `*.lock` files, and every file a Containerfile COPYs;
  - docs/releases;
  - the MCP catalog;
  - test fixtures that model old versions.
- `tests/test_rename_keep.py` lists every K identifier with its file. It fails if one disappears. It also checks that
  `images.build_hash(agent)`, the artex, ssh and team build hashes, and the catalog's hashes are byte-identical before
  and after the rename commit.

---

## 3. The migration at first start

### 3.1 What "first start" means
Every vivar entry point resolves the layout first, through `naming.layout()`. The entry points are the CLI under
either name, the app, the web server, the timers' `update --scheduled` and `schedule tick`, and remote SSH commands.
The resolver returns one of three states:
- **migrated**: the new folders are real and the old ones are links. Use the new paths.
- **fresh**: neither exists. Use the new paths, with no link.
- **legacy**: old real folders, no new ones. Use the **old paths**, unchanged. vivar works fully in this state, so a
  migration that has to wait is never a dead end.

In the legacy state, the entry point tries the migration (3.3):
- **Quiet**: if nothing runs, it migrates at once. The renames take milliseconds. On success there is no box and no
  extra line (quiet-on-success); `--debug` shows one note, and `vivar migrate --status` and the log say it.
- **Something runs, on a terminal**: one question names what runs, e.g. "3 sessions and 1 MCP server run: stop them
  (they can be resumed), then move the data to Vivar? [Y/n]". On yes they are stopped the way `uninstall
  --stop-running` does it (uninstall.py:549-570), then the data moves, then the command goes on.
- **Something runs, in the app**: one dialog with the same question. Yes does it in place (app-builds-what-it-needs).
  No keeps legacy mode, and a banner offers it again.
- **Something runs, non-interactive** (timer, remote command, pipe): it stays legacy and tries again at the next
  start. The answer of `--json` commands carries `"layout": "legacy"`, so a front end can offer the move.

### 3.2 What counts as "runs"
- Starts and sessions that are running or paused, and orphaned ones (`starts.entries()`, RUNNING_STATES).
- MCP servers, services, bridges, a scheduled run in progress, the `web serve` process, and an ARTEX or Cairn worker.
- A 0.2.x app or web process of this user. Detect it through the single-instance socket and lock, and through the
  web pid file.

This reuses `updates.busy_reasons()`. Kept starts that are *stopped* are fine: their containers' bind mounts name the
old paths, which the link keeps valid.

### 3.3 The steps, each recorded in a journal
The journal is `$XDG_STATE_HOME/vivar-migration.json`, a sibling of both trees, written atomically before every step.
The lock is `$XDG_STATE_HOME/.vivar-migration.lock`, an exclusive flock taken by the migration. Every vivar process
takes the shared lock while it resolves the layout, so a process that starts during the move waits milliseconds.
0.2.x processes do not take the lock; step 1 handles them.

0. **Preflight.** No change is made in this step. Checks:
   - The XDG roots are resolved exactly as recorded in the journal. If `XDG_*` differs between the app and the
     shell, each root set migrates on its own.
   - For each of config, state and data, the old folder is a real directory owned by the user, on the same
     filesystem as the new name's parent (`st_dev` equal).
   - **If the old folder is a symlink or a mount point**, it is not moved. The new name becomes a link to the old
     target, so a user who put the data on another disk keeps it there.
   - If the new name exists and is empty, it is removed. If it is non-empty, it is moved aside to
     `vivar.before-<time>`, never merged and never deleted, and the move is reported.
   - At least 1 MiB is free, for the journal and links.
   - **Never copy**: there is no copy fallback when renaming fails (EXDEV), because the data is GiBs and disks are
     full. EXDEV is reported and the folder stays legacy.
1. **Quiesce.** Stop the running items (3.1), or give up. Disable the update and schedule timers (systemd `stop`,
   launchd `bootout`). This keeps a 0.2.x `update --scheduled` from starting mid-move.
2. **Move**, per folder in the order config, then state, then data:
   - `rename(old, new)`;
   - make a symlink at `old.vivar-link-tmp` pointing to the **absolute** new path, then `rename(tmp, old)`. This is
     atomic, and the gap between the two renames is microseconds.
   - If `old` reappeared as a directory in that gap (an old process ran `mkdir -p`): if it holds only empty
     directories, remove it and retry. Otherwise undo this folder's rename and stop with the journal open, so it
     resumes next time.
3. **Rewrite what holds absolute old paths.** The originals are saved in the journal for the way back.
   - The command links in `~/.local/bin` (and `~/.bin`): `sandbox-ai`, `sandbox-ai-app` and `sandbox-ai-update` are
     relinked to `NEW/current/...`. `vivar`, `vivar-app` and `vivar-update` are added.
   - The PATH block in `~/.bashrc` and `~/.zshrc` gets the vivar marker. The old block is replaced in place.
   - Completion files: `vivar` is added, `sandbox-ai` stays (alias).
   - The desktop file: `vivar.desktop` is written and `sandbox-ai.desktop` removed.
   - Timers: new `vivar-update`/`vivar-schedule` units or plists with the new ExecStart path. Old ones are removed.
     Only those carrying the sandbox-ai marker are touched.
   - The app login item `org.sandbox-ai.app` becomes the vivar label.
   - Known JSON records whose path fields start with the old prefix: session.json, run.json of kept starts,
     hosts.json `command` (only when it names this machine's old data path), app settings `sandbox_ai_home` (only
     when it points into the old data folder). Each is rewritten atomically. Path-equality checks then compare like
     with like, and the link covers everything not listed.
   - **The app-env venv is not rewritten.** It is recreated by `install.sh`'s app_dependencies at the next update.
     Until then it works through the link, because its shebangs name the old path.
4. **Re-enable** the timers that were enabled before, and restart what step 1 stopped, if the user asked for that in
   the question. Kept sessions are resumable either way.
5. **Mark done**: `journal.state = "done"`. The journal is kept, because it is the input of `--undo`.

A crash in any step is handled at the next start: the journal is read under the lock. A step marked "begun" is
checked against the filesystem (the rename happened or not), then the migration resumes or rolls back to the last
consistent state. Fault-injection tests cover each step boundary.

### 3.4 The links stay
The link at the old path is load-bearing for:
- stopped kept containers whose bind mounts name it (Podman cannot edit a container's mounts);
- the old venv;
- a rollback to 0.2.x (3.6);
- old remote clients that pass `installed in:` paths.

gc and "clean up old data" must **never** remove it. Later, `vivar migrate --finish` may remove the links, and only
when `podman ps -a`/`volume ls` show no mount source under the old prefix and no file references it.

### 3.5 The way back
`vivar migrate --undo` uses the same lock, the same quiescence and the journal in reverse:
- remove the old-path link and `rename(new, old)`;
- restore the saved links, rc blocks, units and plists, desktop file and JSON fields;
- leave a link `new -> old`, so a vivar binary still finds everything;
- set the state to "undone".

A normal `sandbox-ai update --rollback` (install.sh keeps the last 2 versions, which after the bridge are the bridge
and 0.3.0) works **without** `--undo`: 0.2.x code opens the old paths, which are links into the vivar folders. The
formats are unchanged by the rename, so both directions read the same files. Both orders are tested.

### 3.6 macOS
- The same XDG-style folders under `~` (the code uses them on macOS too). `rename(2)` has the same semantics on APFS,
  and the case-insensitive filesystem raises no conflict with the new names.
- launchd: `launchctl bootout gui/UID ~/Library/LaunchAgents/ai.sandbox-ai.*.plist`, write `ai.vivar.*`, then
  `bootstrap`. The app login item is handled the same way.
- Keychain items keep service `sandbox-ai` (K). The `~/Library/Caches/sandbox-ai` control folders are kept (K→R).
- The app bundle: the package updater installs `Vivar.app` from the dmg and moves `sandbox-ai.app` to the Trash,
  which is recoverable. The Dock item is lost (Q6).
- **podman machine**: bind mounts resolve the link inside the VM through the `/Users` share. The absolute link target
  is also under `/Users`, so it works, but it must be tested live on the Mac (test-on-mac-always), including a
  stopped kept start resumed after the move.

### 3.7 Remote hosts
- **A vivar machine managing a 0.2.x host.** OWN_COMMAND tries `~/.local/bin/vivar`, then `~/.local/bin/sandbox-ai`,
  then `vivar` and `sandbox-ai` on PATH. Only old env names are sent. Version lines `sandbox-ai X` and `vivar X` are
  both parsed. `EXECUTABLE` accepts `/current/(sandbox-ai|vivar)`.
- **A 0.2.x machine managing a vivar host.** It works through the K rules: `~/.local/bin/sandbox-ai`, the
  `sandbox-ai X` first line, `current/sandbox-ai`, `SANDBOX_AI_*` read, and fix commands starting with
  `"sandbox-ai"`.
- **`vivar hosts update HOST`** installs vivar there, then runs `vivar migrate --if-quiet --json` on the host as its
  last step. If the host is busy, the answer lists what runs there, and the app offers "stop them on HOST and move"
  in place (remote-parity). It never moves the data by surprise while that host's sessions run.
- **A host on auto update** follows the bridge by itself (section 4). Its migration then happens at its next vivar
  start, quietly or deferred under the same rules.

---

## 4. The update redirect in the last 0.2.x

### 4.1 Mechanism: a signed MOVED record, followed by bridge-capable code
- A release of the **old** source carries an asset `MOVED.json` that is **listed in its signed SHA256SUMS**:
  `{"schema": "moved", "version": 1, "name": "vivar", "source": "https://github.com/c0decave/vivar", "from":
  "0.3.0"}`.
- Bridge-capable code reads it at each check, whether through install.sh `--check`/`--fetch` or package_update. That
  code is updates.py, package_update.py, install.sh and release_assets.
- It follows the record only when all of these hold:
  - the record verifies under the installed `release-signers`;
  - the target is https, or http to localhost (the existing token rules);
  - the configured source **is the old default**, or a source that itself publishes the record. An explicitly
    chosen Gitea mirror follows its own record and is never sent to GitHub;
  - at most one hop, with no loops.
- When it follows, the new source's latest release is fetched and checked **exactly as today**: SHA256SUMS signed by
  a key of the **installed** `release-signers`, then the file's hash, never a downgrade. The record grants no trust of
  its own.
- The source counts as the old default when `update_source` is unset, or equals the old default URL (normalised:
  case, trailing `/` or `.git`), or `SANDBOX_AI_SOURCE` equals it.
- Following the record changes the **effective** source only. The stored `update_source` is changed by vivar's
  migration (step 3, to the new default), not by the 0.2.x code. A rollback therefore still follows the record.
- Asset names per version: `release_assets.bundle(version)` and the rest return the vivar names for versions ≥ 0.3.0.
  install.sh's own bundle regex accepts both. The existing tests/test_release_assets.py keeps the copies in step.
- The install of 0.3.0 by the bridge: the **bridge's** install.sh unpacks the vivar bundle into the **old**
  `DATA/versions/0.3.0` and switches `current`. This works because the tree layout is K: `sandbox/agent_sandbox.py`,
  the `sandbox-ai` script and `projects/sandbox-ai-app` are all still there. The move to `~/.local/share/vivar` is
  vivar's migration at its first start, not the installer's job. One implementation of the move exists, in Python,
  and install.sh calls it for fresh installs over an old layout.
- Packages:
  - pyz and AppImage: the file is replaced in place, and its name stays.
  - The macOS app: `Vivar.app` is installed and the old app goes to the Trash.
  - pip: `sandbox_ai_app-0.3.0` and `vivar-0.3.0` are installed into the same environment (Q2), and the migration
    links `~/.local/bin/vivar` when `~/.local/bin/sandbox-ai` points into that environment (pipx).

### 4.2 Signature trust
**Recommendation: the same key, principal and namespace.** vivar releases are signed with the current release key
under `release@sandbox-ai` / `sandbox-ai-release`. These strings are internal (K). Every installed version since
signing began verifies vivar 0.3.0 with no trust change. A vivar-named key can come later through the **existing**
rotation: a release signed by the old key lists the new one, and the new key counts from the next update. The MCP
`sandbox-ai-mcp` namespace stays the same.

### 4.3 How an older installation gets there
- A 0.2.x installation before the bridge asks `c0decave/sandbox-ai` releases/latest. That release is the bridge,
  signed by the same key, so it is installed by the normal update in modes notify, download or auto.
- The bridge then follows MOVED to vivar 0.3.0. The second hop comes in the same scheduled run: after a successful
  install, the bridge runs one more check at once instead of waiting a day.
- In mode notify, the user sees two notices, "0.2.9x" and then "0.3.0 (Vivar)". Q5 offers a combined one.
- Installations that cannot update themselves (very old ones, a git checkout) get the one line, which names vivar
  and the command to run.
- **Invariants for the sandbox-ai repo after 0.3.0:**
  - its releases/latest must stay the bridge. No vivar release is ever published there. The `osv-malicious` release
    stays non-latest, as today.
  - its OSV dumps keep being published for a transition time (Q3); otherwise pre-bridge installations fall back to
    building the dumps themselves, a download of several hundred MB a day.
- A **remote host** on 0.2.x with auto update does the same by itself. A host managed by a vivar machine gets
  `hosts update`, which can install vivar directly, from here or by download.

### 4.4 The flag
The MOVED-following code lands **inert** in 0.2.91 behind `update_follow_moved` (a hidden defaults key and
`SANDBOX_AI_UPDATE_FOLLOW_MOVED=1`), default **off**. This allows e2e tests against the local Gitea and the private
vivar repo with a token. The final 0.2.x turns the default **on**. Even then nothing happens until a MOVED record is
published, which is a second, server-side switch that is signed and can wait for release day.

---

## 5. Phases

### Phase A: lands in 0.2.91 / 0.2.9x, with no visible change
1. `sandbox/naming.py`: the product and command names, `env()` with the fallback (reading only, old names still
   written), and `dirs.config()/state()/data()/cache()/runtime()` returning **the old paths** for now. The 285 path
   joins (CLI 232, app 53) move onto it mechanically; each module's tests stay green.
2. Recognition of the new names wherever something is parsed:
   - SAID_LABEL;
   - the remote version line;
   - the `EXECUTABLE` regex;
   - OWN_COMMAND's search order;
   - fix-command `argv[0] in {"sandbox-ai","vivar"}`;
   - the app's prefix strippers and regexes (live_fixes, canary_pause, backend_04);
   - AppRun's argv0 dispatch;
   - completion for both command names;
   - every marker (old and new) recognised by uninstall, schedule, completion and canary cleanup;
   - policy read from both `/etc` paths (strictest).
3. `release_assets` per-version names, install.sh's bundle regex for both names, and the MOVED reader and follower
   behind the flag (4.4).
4. The migration module and its tests (no entry point calls it yet). `sandbox-ai migrate --status/--dry-run` hidden.
5. `tests/test_rename_keep.py` (keep-list plus build-hash invariance) and the codemod script with its include and
   exclude sets, run only in a test that checks its output on a copy.
6. The vivar alias package gets `vivar-app` and pins `sandbox-ai-app==X`. It is published in lockstep from now on.

### Phase B: the final 0.2.x, the bridge
1. `update_follow_moved` defaults to on. A README notice (sandbox-ai repo, short, readme-style) and one line in the
   release notes.
2. Signed with the same key and published to GitHub and Gitea `sandbox-ai` as usual. **No MOVED yet.**

### Phase C: 0.3.0 Vivar
1. naming.py flips: the new paths, and the migration is called at first start (section 3).
2. The codemod over brand text: help, messages, UI, translations (keys and values together), web, docs, the skill
   (renamed to `vivar`, gen_skills), the desktop file, Info.plist, intro wordmark glyphs, window titles and package
   file names.
3. The commands `vivar`, `vivar-app` and `vivar-update` become primary, with the aliases kept. Timers and login
   items get their new names through the migration.
4. The vivar repo:
   - it goes public;
   - CI workflows are copied (and named, workflow-file rule);
   - repo secrets are set;
   - PyPI trusted publishing is configured for **both** projects on `c0decave/vivar`;
   - the Gitea `vivar` repo is created;
   - release.py and publish_release.py get the new defaults.
5. Release day, in this order:
   - vivar 0.3.0 on Gitea, then GitHub and PyPI (the weekend rule), complete with all artefacts;
   - then MOVED.json added to the bridge release on each sandbox-ai source (a re-signed SHA256SUMS);
   - then the sandbox-ai README notice points at the live vivar repo.
6. Videos re-recorded or kept (Q9). Screenshots updated.

### Phase D: later or never
- `migrate --finish` (remove the links when nothing references them).
- Runtime and control folder names.
- The supervisor scope name.
- `.vivar.json` beside `.sandbox-ai.json`.
- A vivar-named release key, through rotation.
- Stop writing old env names into sandboxes (only after a deprecation period).
- The MCP catalog repo or image names: **recommend never**.
- Python import packages: never.

### Tests that must exist
- **Migration round-trip** on Linux and macOS: migrate, then undo, then migrate again. Inodes are preserved, the tree
  listing is identical, and the links, units, rc blocks, desktop file and JSON fields are restored. Also a 0.2.x
  rollback without `--undo` works through the links.
- **Crash at every journal step**, with resume or rollback at the next start (fault injection per step).
- **Concurrency**:
  - two vivar processes starting at once;
  - a vivar process starting mid-move, which waits on the shared lock;
  - an "old process" that `mkdir -p`s the old path in the rename gap;
  - XDG roots that differ between processes.
- **Preconditions**: the old folder is a symlink or mount point; EXDEV; the new folder exists and is non-empty (moved
  aside, nothing lost); the disk is full; the old folder belongs to another user.
- **Busy**: a running, paused or orphaned session, an MCP server, `web serve` or an old app. Terminal: one question.
  App: one dialog. Non-interactive: legacy mode with full function and `"layout": "legacy"` in `--json`.
- **Stopped kept start after the move**: resumed, its mounts valid through the link. Live with Podman on Linux and
  with podman machine on the Mac.
- **Alias parity**: for every subcommand, `sandbox-ai ... --help/--json` against `vivar ...` gives equal output
  except the name, the same exit codes, and the `sandbox-ai` version line kept exactly. Also for the AppImage (argv0
  link), the pyz, pip/pipx scripts and the macOS app.
- **Old-label recognition**: containers, pods, volumes, images and service volumes created by a real 0.2.x build are
  listed, stopped, resumed and gc'd by vivar.
- **Env fallback**: every `VIVAR_X`/`SANDBOX_AI_X` pair, including precedence and a differing pair. Security
  switches tested by name.
- **Policy**: `/etc/sandbox-ai/policy.json` alone is enforced by vivar; both present gives the strictest.
- **Remote matrix** (real SSH, `SANDBOX_AI_TEST_REAL_SSH`): local vivar with a remote 0.2.x, and local 0.2.x with a
  remote vivar. Covered: version, install, update, uninstall, run, attach, fix commands, env names and
  `migrate --if-quiet` when busy.
- **Update redirect e2e** (local Gitea with a `sandbox-ai` repo holding the bridge and MOVED, and a `vivar` repo
  holding 0.3.0):
  - from an old 0.2.x, and from 0.2.91 with the flag;
  - for each kind: user, system, pyz, AppImage, pip, pipx, macos-app;
  - refusals: MOVED unsigned or badly signed; MOVED pointing at http or a loop; vivar release unsigned or signed by
    an unknown key; a downgrade; an explicitly chosen non-default source without its own MOVED (not followed).
- **The keep-list and build-hash invariance** (test_rename_keep.py). The translation "no missing key" tests pass
  after the codemod.
- **Uninstall** of a migrated installation removes the vivar and sandbox-ai links, units, markers and the desktop
  file, and `--purge` removes both folder names (the link and the real folder).
- **Web**: old localStorage values are carried over once.
- **Skill delivery**: `vivar` delivered and the old `sandbox-ai` copy removed from kept HOMEs. Agent env carries both
  `SANDBOX_AI_RUN` and `VIVAR_RUN`.

---

## 6. Open questions (most important first, each with a recommendation)

1. **Is the folder move really "at first start", or at the first start that is quiet?** Recommendation: **at the first
   quiet start**. When something runs: one question on a terminal or in the app, and legacy mode without a move when
   non-interactive (timer, SSH). vivar works fully on the old folders until then, so nothing is ever stopped without
   the user's yes.
2. **Which PyPI distribution owns the files?** Recommendation: **`sandbox-ai-app` keeps owning the files**, and
   `vivar` stays a thin distribution with the commands `vivar` and `vivar-app`, `vivar==X` requiring
   `sandbox-ai-app==X`. Docs say `pipx install vivar`. Flipping ownership to `vivar` means pip installs vivar's
   files, then uninstalls the old sandbox-ai-app and deletes the same paths, which would break pip upgrades.
3. **How long do the sandbox-ai repo's OSV dumps and the bridge stay maintained?** Recommendation: OSV dumps
   published to both repos for 6 months. The bridge stays the latest release there **forever**, with no other
   release after it. The README notice is permanent.
4. **Gitea**: a new `vivar` repo beside `sandbox-ai` on the local Gitea, with its own MOVED record? Recommendation:
   yes, mirroring GitHub. "Push locally" becomes the vivar repo from 0.3.0 on, and the memory rule is updated then.
5. **One notice or two for notify-mode users** (bridge, then 0.3.0)? Recommendation: the bridge installs, then checks
   again at once, and the notice says "0.3.0 (Vivar)" once. In notify mode, the bridge's own notice names Vivar
   directly.
6. **macOS bundle**: `Vivar.app` with id `io.github.c0decave.vivar`, the old app moved to the Trash? Recommendation:
   yes. It is ad-hoc signed, so the permissions are asked again after every update anyway, and the cost is only the
   Dock item.
7. **Wordmark and intro**: "Vivar" in Space Grotesk Bold next to the unchanged "[ai]" mark. What colour replaces the
   teal "-ai" accent? Recommendation: an ink "Viv" with a teal "ar", or plain ink "Vivar" with the teal kept for the
   mark only. The user decides.
8. **The case of the name.** Recommendation: "Vivar" in prose and the app name, `vivar` for commands, folders,
   packages and the repo. `VIVAR_` for env vars.
9. **Videos**: re-record all page videos with "Vivar" spoken before 0.3.0, or ship 0.3.0 with the old ones and
   re-record later? Recommendation: ship with the old ones (the content is right, only the spoken name is old) and
   re-record with the voice plan. The asset is renamed to `vivar-videos.tar` only when the new set exists.
10. **The `sandbox-ai-mcp` catalog repo and ghcr images**: rename too? Recommendation: **no, keep them forever.** The
    URLs are compiled into every installed client, the OAuth client-ID URL is registered at MCP servers, and the
    images are digest-pinned. The catalog's README can call itself "the MCP catalog of Vivar".
11. **The skill name**: `vivar` only, or both? Recommendation: `vivar` only, with the description "Vivar (formerly
    sandbox-ai) ...", so agents that remember the old name still match it. The user's memory files should be updated
    on the merge.
12. **Release key**: keep the same key and namespace for vivar? Recommendation: yes for 0.3.0. A vivar-named key
    only through the existing rotation, if ever.
13. **System installations** (`/usr/local/lib/sandbox-ai`): move them on the first `sudo vivar update`, with a link?
    Recommendation: yes, and never from a user's start.
14. **The maintainer's own folders** (`~/.config/sandbox-ai/release.json`, `~/.local/state/sandbox-ai-release`):
    Recommendation: release.json moves with config, and release.py reads `vivar-release` with the old name as a
    fallback.
