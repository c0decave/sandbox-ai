---
name: sandbox-example
description: Explains the sandbox-ai environment this agent runs in - the project at /work, the network allow-list, what is kept between runs and where memory lives. Use when the user asks about the sandbox, when a download or connection is blocked, or when deciding where to keep notes.
---

# The sandbox-ai environment

- **Project**: the first workspace is at `/work`; further workspaces are under `/workspaces/NAME`. Only these
  directories are shared with the host.
- **Network**: outbound connections are limited to an allow-list. When a download, `git push` or API call fails with
  a connection or DNS error, the host is most likely not allowed. Name the host to the user; they can allow it with
  `--allow-host HOST` and see what was blocked with `sandbox-ai logs`.
- **Privacy check**: `git commit` and `git push` run sandbox-ai's privacy hooks. When a push to a public remote is
  refused because it would publish a private path, address, account name or token, remove that from the commits or
  ask the user; do not bypass the hooks. Every write to a public host (an issue, comment, release, a form) is
  checked too: change the text, check it first with `sandbox-ai-privacy-check FILE`; repeated refused writes or
  pushes pause both for 15 minutes.
- **HOME** (`/root`) is kept when the start ends and comes back with `sandbox-ai resume NAME`, unless the start ran
  with `--no-keep` or in the security mode `paranoid`; a new start begins with a fresh one.
- **Memory**: `~/.letta/AGENTS.md` (sandbox-ai's notes about this project: read them when you start a task here;
  your own memory - memory blocks, MemFS, conversations - is in `~/.letta/lc-local-backend`, kept with this HOME).
  It belongs to this project only: sandbox-ai keeps it between runs, and it never reaches other projects or the
  agent's own setup on the host. Put lasting notes about this project there.
- **Kits**: skills (in `~/.letta/skills`) from sandbox-ai kits are read-only in the sandbox. The user changes them
  on the host, in `~/.local/share/sandbox-ai/home/letta/` or a kit under `~/.local/share/sandbox-ai/kits/`.

More in the skill `sandbox-ai`, which sandbox-ai ships beside this one. This is sandbox-ai's example skill. Edit or
delete it on the host in `~/.local/share/sandbox-ai/home/letta/skills/sandbox-example/`; a deleted example is not
created again.
