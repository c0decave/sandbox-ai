# sandbox-ai guide

[Deutsch](de/README.md) · [README](../../README.md) · [Quickstart tutorial](../../QUICKSTART.md)

The guide behind the short README: one page per topic, each with a short summary and a table of contents at its top. Start with the page you need; they do not have to be read in order.

| Page | What it covers | Chapters |
|---|---|---|
| [Overview](overview.md) | What sandbox-ai is, who it is for, and a look at the app. | A look at the app |
| [Install and images](install.md) | Requirements, the four ways to install, updates, the `sandbox-ai` command and the agents' images. | Requirements; Installation and updates; The sandbox-ai command; Images: build and update |
| [Starting an agent](start.md) | Every way to start an agent and every start option, with examples. | Starting an agent |
| [Sessions and project setup](sessions.md) | Names, detaching, keeping and resuming a start; tmux mode; project configuration and the wizard. | Every start: names, detach, keep, resume; tmux mode; Project configuration and wizard |
| [Workspaces, logins and kits](workspace.md) | What the agent sees (mounts), how it logs in, and the kits, memory and plugins it gets. | Workspaces and mounts; Authentication and state; Kits, project memory and plugins |
| [Network, VPN and the proxy](network.md) | What the agent may reach: network policy, VPN and Tor, and the connection proxy that checks every request. | Network policy; VPN; Connection proxy |
| [LLM servers](llm.md) | Local and remote LLM servers for the agents: registering, using and tuning them. | LLM servers: local and remote |
| [MCP servers](mcp.md) | Local MCP servers: add, sign, start, limit and connect them to an agent. | Local MCP servers |
| [SSH keys the agent never sees](ssh.md) | The SSH proxy (default), the MCP server and the key container: plain ssh for the agent, everything recorded, watched live, typed into and ended by you. | The three modes; Quick start; What is recorded; Watch, type, end; Shells and forwards; Host keys and cryptography; Limits |
| [The prompt library](prompts.md) | Saved instructions and first prompts for your agents: templates and your own, appended to or replacing the built-in prompt, per start, project, preset or default. | Two kinds; Use them; Appended or replacing; Your own, templates, import and export; In the app and in teams |
| [Other hosts](hosts.md) | Managing other machines and LXC containers over SSH. | Other hosts |
| [Approvals, rulesets and safeguards](approvals.md) | How a blocked request becomes a question, the rulesets that allow, ask or deny, and the warnings. | Approvals and browser requests; Rulesets; Safeguard warnings |
| [Logs, activity and privacy](observe.md) | What you can see of a run (logs, activity, reports), schedules, telemetry, and the privacy check before a push. | Egress and file access logs; Agent activity; Telemetry of the agents; Privacy check before publishing; Reports; Scheduled runs |
| [GUI apps, toolchains and hardware](environment.md) | Browsers and GUI apps in the sandbox, build tools mounted in, and devices and GPUs. | GUI apps and browsers; Toolchains: build tools mounted in; Hardware: devices and GPUs |
| [Security](security.md) | Security modes, the sandbox's isolation, canary files, secrets, limits and the administrator's policy. | Security modes; The sandbox's isolation; Containers inside the sandbox; Resource limits; Administrator policy; Permission-free agents; Canary files; Secrets |
| [Web interface and desktop app](interfaces.md) | The two graphical ways to work: the web interface and the desktop app. | Web interface; Desktop app |
| [Option reference](reference.md) | Every launcher option, grouped by topic. | Option reference |
| [Testing, troubleshooting and limits](troubleshooting.md) | How to test an install, what to do when something fails, and what does not work yet. | Testing; Troubleshooting; Limits and remaining work |

Other documents: [Quickstart tutorial](../../QUICKSTART.md) · [Integrations](../../INTEGRATIONS.md) · [Proxmox LXC](../../PROXMOX_LXC.md) · [Learning video](../video/README.md) · [Release notes](../releases/)
