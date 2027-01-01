# sandbox-ai documentation

- [English README](README.md), [guide](docs/guide/README.md) and [quickstart tutorial](QUICKSTART.md)
- [Deutsche README](README_DE.md), [Anleitung](docs/guide/de/README.md) und [Schnellstart-Tutorial](QUICKSTART_DE.md)
- [Integrations](INTEGRATIONS.md), [Proxmox and LXC](PROXMOX_LXC.md)
- [Releasing](RELEASING.md); validation reports: run the live tests, they write `evidence/` (not versioned)

| Command | Purpose |
|---|---|
| `sandbox-ai` | One command for all tools below, plus `doctor`, `logs`, `activity`, `privacy-check`, `update`, `version`, `completion` |
| `sandbox-ai claude\|codex\|opencode` | Start an agent in the sandbox |
| `sandbox-ai list`, `rename`, `attach\|pause\|resume\|stop\|delete NAME`, `gc` | Every start by its name: what runs and what is kept, detach and come back, rebirth of a kept start |
| `sandbox-ai build` | Build the agent images from the newest releases, their extensions, the team image and the VPN container |
| `sandbox-ai images` | The agent images, their packages, extensions, recipes and variants; your own images from registries and Containerfiles (services, bases of variants) |
| `sandbox-ai wizard` | Create, edit and trust project configurations; list local LLM models |
| `sandbox-ai presets`, `sandbox-ai demo-device` | Ready setups for `--preset`; an emulated serial device to practise on |
| `sandbox-ai net`, `devices`, `limits` | Change what a running sandbox may reach, its devices and limits; take back its taint; end it |
| `sandbox-ai approvals`, `canaries` | Answer what running sandboxes ask; the decoy files of the runs |
| `sandbox-ai rules` | Check rulesets, show a start's rulesets with where each comes from, make a running sandbox read its HTTP rules anew |
| `sandbox-ai secrets`, `git-logins`, `publish-logins`, `identities` | Keys and tokens in your keyring; Git and publish logins added by the connection proxy; who a start works as |
| `sandbox-ai llm` | LLM servers (local or remote) for `--llm`; keys stay with the connection proxy |
| `sandbox-ai vpn` | VPN profiles for `--vpn` (WireGuard, OpenVPN, Mullvad, Tailscale, Tor) |
| `sandbox-ai login` | Login store: log in inside a sandbox, kept for all sandboxes of an agent |
| `sandbox-ai plugins`, `sandbox-ai kits` | Plugin store: install the Claude plugins the kits declare, read-only in every sandbox; see and change kits |
| `sandbox-ai team` | A team of agents, one sandbox each, with a task board |
| `sandbox-ai hosts`, `sandbox-ai web`, `sandbox-ai defaults` | Other machines over SSH; the web interface; your defaults for every start |
| `sandbox-ai session` | The older form of list, attach, pause, resume, stop and delete |
| `sandbox-ai mcp` | List, start and stop local MCP server sandboxes, add servers from the catalogs |
| `install.sh`, `sandbox-ai-update` | Install or update to the newest release; `--check`, `--uninstall` |
| `scripts/make_dist.py`, `scripts/publish_release.py` | Build `dist/` and publish a release ([RELEASING.md](RELEASING.md)) |
| `scripts/make_pyz.py`, `scripts/build_appimage.sh`, `scripts/build_macos_app.sh`, `scripts/e2e_package.sh` | Build `sandbox-ai.pyz`, the AppImage and `sandbox-ai.app`, and check each as a user would start it |
| `scripts/live_check.py` | Every live suite that needs no login, against this host's Podman and Bubblewrap, with a report |
| `scripts/live_check.sh` (`scripts/live_gaps.py`) | Every live check the development sandbox cannot run, with its own HOME and folders, one redacted report ([docs/LIVE_CHECK.md](docs/LIVE_CHECK.md)) |

| Module | Role |
|---|---|
| `sandbox/agent_sandbox.py`, `sandbox/launcher_NN_topic.py` | Host launcher (the file holds imports, the first constants and the loader of its parts, which it runs in its own namespace): options, policy, credentials, Podman/Bubblewrap commands |
| `sandbox/runtime.py`, `sandbox/runtime_NN_topic.py` | Runs inside the sandbox (mounted there with its parts, which it runs in its own namespace, beside the small `mcp_bridge.py` and `agent_helpers.py`): bootstrap, guard, loggers, connection proxy, DNS stub, display, terminal relay (its two relays run from part 0, `runtime_00_terminal_relay.py`, alone), the tmux windows' helpers and Landlock (`runtime_23_windows_landlock.py`: the agent's confinement, its exit and the session's end run part 0 and it alone), MCP ends |
| `sandbox/modes.py` | Security modes, from `lax` to `paranoid` |
| `sandbox/rules_cmd.py` | `sandbox-ai rules` (check, show, reload) |
| `sandbox/procinfo.py` | Processes of the host: `/proc` on Linux, `sysctl` and `libproc` on macOS |
| `sandbox/sessions.py`, `sandbox/starts.py` (runs its parts, `sandbox/starts_NN_*.py`, in its own namespace), `sandbox/home_review.py` | Background sessions with tmux and kept starts; the registry of every start (list, names, history, gc); the review of a kept HOME before it comes back |
| `sandbox/net.py`, `sandbox/devices.py`, `sandbox/workspaces.py`, `sandbox/approvals.py` (runs its parts, `sandbox/approvals_NN_*.py`, in its own namespace) | Changes to a running sandbox (network, taint, stop; devices and limits; workspaces added and taken back); questions and their answers |
| `sandbox/keep.py` | What a running start got that its project file lacks, saved there (`sandbox-ai keep`, the question at a stop) |
| `sandbox/privacy.py`, `sandbox/canary.py` | The privacy check of commits and pushes; decoy files with tokens made for each run |
| `sandbox/secret_store.py`, `sandbox/git_logins.py`, `sandbox/publish_logins.py`, `sandbox/identities.py` | Secrets in the keyring or private files; logins the connection proxy adds on the wire; identities |
| `sandbox/mcp.py` (runs its parts, `sandbox/mcp_NN_*.py`, in its own namespace), `sandbox/mcp_rootfs.py`, `sandbox/mcp_egress.py`, `sandbox/mcp_demo.py`, `sandbox/agent_mcp.py` | MCP server sandboxes (each server's network decided in one place, `server_network`, and proven after its start, `verify_network`); catalog servers under Bubblewrap; each networked catalog server's egress rules (the internet, not your local network; only its hosts for an allowlist entry) loaded into its namespace before it runs; built-in test server; an agent as another agent's helper |
| `sandbox/team.py`, `sandbox/team_board.py` | Teams of agents and their task board (an MCP server) |
| `sandbox/vpn.py`, `sandbox/vpn_runtime.py` | VPN profiles, checks and the VPN container's runtime; the guard of an MCP server behind a VPN (`--internal-mcp-guard`: its container created in the VPN container's namespace by ID, inspected, started only then) and the proofs of a VPN container and a pod (`check_vpn_container`, `check_pod_vpn`, the runtime's `killswitch`) |
| `sandbox/wizard.py`, `sandbox/projectfile.py`, `sandbox/presets.py`, `sandbox/presets/` | Project wizard and local LLM discovery; the checks of a project file with line and column and the options with help and example for its editors (`wizard check`, `wizard options`); presets and the built-in ones |
| `sandbox/llm.py` (runs its parts, `sandbox/llm_NN_*.py`, in its own namespace) | LLM endpoints: store, URL rules, model listing and `llm check`, the agents' configuration for `--llm`, the proxy's key entry |
| `sandbox/main.py`, `sandbox/doctor.py`, `sandbox/logs.py`, `sandbox/activity.py`, `sandbox/login.py` | `sandbox-ai` dispatcher, host check, log summary, the agents' timeline, login store |
| `sandbox/kits.py`, `sandbox/kitctl.py`, `sandbox/plugins.py` | Kits (read-only skills, agents, commands, prompts, hooks), project memory, plugin declarations and store; `sandbox-ai kits` |
| `sandbox/images.py`, `sandbox/services.py`, `sandbox/build_image.sh`, `sandbox/Containerfile.*` | Image extensions, recipes and variants; your own images (pinned by digest, unchecked) and the services beside the agent (`--service`); image builder; the images |
| `sandbox/hosts.py`, `sandbox/webui.py` (runs its parts, `sandbox/webui_NN_*.py`, in its own namespace), `sandbox/web/`, `sandbox/defaults_cmd.py` | Other hosts over SSH; the web interface; `sandbox-ai defaults` |
| `sandbox/demo_device.py`, `sandbox/completion.py`, `sandbox/release_keys.py`, `sandbox/textout.py`, `sandbox/helpstyle.py`, `sandbox/progress.py` | The emulated serial device; tab completion; release signing keys; tables for list and show commands (how long ago, ~ for HOME, cut with …); the Docker-like help of every command (usage, options one line each, topics, examples); what a start and a build say while they prepare (podman's output bounded, secrets masked) |
| `sandbox/templates/`, `sandbox/marketplace/`, `sandbox/builtin/` | Default kit per agent (example skill, memory template); sandbox-ai's own Claude marketplace with the demo plugin; the built-in skill `sandbox-ai` (written with the example skills by `scripts/gen_skills.py` from `scripts/skill_source/`) and built-in kits (the vendored third-party skills in `builtin/kits/NAME/skills`, shared by the kit's agent folders; provenance in `kit.json`, review in `docs/skills-review.md`) |
| `sandbox/recipes/` | The npm lockfiles the image recipes `hyperframes` and `playwright` install from (`npm ci --ignore-scripts`) |
| `sandbox/cli.py`, `scripts/dist_boot.py` | Entry points of the PyPI package; the start of the ready-made packages |
