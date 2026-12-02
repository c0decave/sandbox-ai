# Changing a running sandbox's security mode: the backend API

For code that builds on `sandbox-ai mode` (the operator mode, scripts, other pages). The user-facing description is
in the README, "Changing the mode of a running sandbox"; the table of what changes live and what only a restart
changes is in `sandbox/modes.py` (docstring and `SWITCH`) and `sandbox/runtime.py` (above `mode_base`).

## Rules every caller keeps

- **Stricter** is applied at once, without a question.
- **Laxer** (a laxer mode, or a change that opens anything: the plan's `"confirm": true`) only after a human's yes.
  `--yes` (and the app's `mode_set`, which always passes it) states that this yes was given - never pass it on an
  agent's or a program's own decision.
- **A restart** ends what runs in the sandbox: asked for by name (`--restart`), never implied by `--yes`.
- **Floors refuse**, with the reason: the administrator's `min_mode`, a preset's mode, `--mode-at-least`. The
  launcher checks them (`modes.switch_refusal`) and the sandbox's supervisor checks them again (`RunMode.switch`),
  so a request written by hand to the control socket is refused too.
- Nothing is widened silently: the supervisor never opens more than the start had (`mode_base_within`); what a laxer
  mode opens beyond that goes through `sandbox-ai net allow` with its checks. Every change is recorded (below).

## 1. The command line (the stable contract)

```
sandbox-ai mode [RUN] [--json]                                    the mode now and what it can change to
sandbox-ai mode [RUN] MODE [--dry-run] [--yes] [--json]           plan / apply the live part
sandbox-ai mode [RUN] MODE --restart [--drop-option NAME[=VALUE]]... [--yes] [--json]
```

Exit status 0: done (or shown); 1: refused, nothing done (`"refused"`), or a restart that failed
(`"restart_error"`, the live part of a stricter change holds already). `--json` prints one object; an error that is
not a refusal is `{"error": "..."}` (and the text on stderr).

Show (`mode RUN --json`):

```json
{"name": "web", "run": "run-...", "mode": "high", "started": "medium", "changed": "2026-11-24T10:30:00Z",
 "origin": "sandbox-ai mode, ... (it started as medium)", "floor": {"mode": "medium", "by": "--mode-at-least medium"},
 "live": true, "live_why": null, "restartable": true, "restart_why": null,
 "pending": ["limits: memory 4g, pids 2048"],
 "modes": [{"name": "lax", "summary": "...", "direction": "laxer", "refused": "below the floor ..."}, ...]}
```

Change (`mode RUN MODE [--dry-run] --json`):

```json
{"name": "web", "run": "run-...", "was": "medium", "mode": "high", "started": "medium",
 "direction": "stricter", "refused": null, "confirm": false,
 "opens": [], "closes": [{"kind": "hosts", "values": ["example.org"], "text": "HTTPS to example.org"}],
 "reset": true,
 "live": [{"key": "rules", "text": "..."}],
 "restart": [{"key": "limits", "text": "limits: ...", "value": "..."}, {"key": "option", "text": "...", "value": "--allow-host example.org"}],
 "drop": ["allow-host"], "can_live": true, "live_why": null, "can_restart": true, "restart_why": null,
 "applied": {"live": true, "restart": false}, "restart_error": null, "notes": []}
```

- `direction`: `same`, `stricter`, `laxer`. `confirm`: the human's yes is needed (laxer, or `opens` not empty).
- `opens` / `closes`: `[{"kind", "values", "text"}]`, kind `everything | hosts | net | tcp | dns | port | run`
  (`run`: what was allowed during the run, taken back by `high`/`paranoid`; then `reset` is true).
- `live`: what changes at once; `restart`: what only a restart sets (keys of `modes.SWITCH`, and `option` for a
  saved start option the new mode refuses - `drop` names them for `--drop-option`).
- `can_live` / `live_why`: false for a run of an older sandbox-ai, one without the connection proxy, a task without
  a kept start. `can_restart` / `restart_why`: false for a task without a kept start, `--no-keep`, and `paranoid`
  (keeps no HOME).
- A run of a sandbox-ai without the command answers "unknown command ... mode": the app maps that to
  `backend.MODE_OLD` ("update it"), the web service to a 502 with the same words.

## 2. Python, in process (`sandbox/mode_cmd.py`)

| Function | Does |
|---|---|
| `show(name)` | the show object above |
| `prepare(record, target)` | the change object as it would be (nothing changed); private keys `_request` (what the supervisor is sent), `_allow` (`net allow` options), `_start`, `_wildcards`, `_canary` |
| `switch(name, target, do_restart=False, yes=False, dry=False, drops=(), out=print, read=None)` | the whole change, with the rules above; `read(question)` answers the terminal questions (tests, a caller with its own dialog) |
| `public(change)` | the object without the private keys (what `--json` prints) |
| `main(argv, out=print, read=None)` | the command |

`modes.py`: `NAMES`, `STRICT`, `rank`, `SWITCH` (per key: `live`, `restart`, `both`), `switch_refusal(target,
current, policy, policy_path, floor)`, `switch_argv(l, agent, options, name)` (the options without what NAME
refuses), `runtime_record(l, a)` (the record the supervisor holds: `name, origin, refuses, approval_scope,
floor?`).

## 3. The desktop app (`projects/sandbox-ai-app/sandbox_ai_app/backend.py`)

On any host of `sandbox-ai hosts` (through `hosts run`, as every run command): `SandboxAI.mode_show(run,
host="local")`, `mode_plan(run, mode, host)` (`--dry-run`), `mode_set(run, mode, restart=False, drop=(), host)`
(passes `--yes`: get the human's yes first - `security_mode.change` shows `plan_text` and `choices` and does).
Each returns the objects above or raises `ValueError` (its text, or `MODE_OLD`). `mode_entry(run_json)` and
`mode_of_record(list_entry)` read the mode now, the start's mode and what is pending from run.json / `sandbox-ai
list --json`. UI: `security_mode.menu_for(parent, instance, choose)` (the "Security mode ▸" submenu) and
`security_mode.change(page, sai, instance, mode, restart)`.

## 4. The web service (`sandbox/webui.py`)

- `GET /api/hosts/<host>/mode/<name>`: the show object.
- `POST /api/hosts/<host>/mode/<name>` with `{"mode", "dry_run"?, "restart"?, "drop"?: [names]}`: the change
  object. The service plans first; a change with `"confirm": true` needs `{"confirm": true}` (refusal
  `confirm: "mode-laxer"`), and so does every restart (`"mode-restart"`).

## 5. The supervisor (control op `"mode"`, `sandbox/runtime.py` `RunMode`)

On the run's control socket (`net.ask(run_directory, request)`), as `sandbox-ai net` uses it:

- `{"op": "mode"}`: `{"ok", "mode": the record, "started", "changed", "live", "ask", "narrowed"}`.
- `{"op": "mode", "mode": {"name", "origin", "refuses", "approval_scope"}, "ruleset": the mode's ruleset or null,
  "settings": {"packages", "secrets", "canary_block"}, "base": {"all", "nets", "https", "tcp", "dns", "loopback"} or
  null (the start's own, unnarrowed), "reset": bool}`: the same plus `"was"`, `"network"`, `"reset"`.
  Refused (nothing changed) below `min_mode` or the start's floor, for a strict mode without its refusals, scope,
  ruleset and base, for a base with more than the start had, and in a run without the proxy. Build requests with
  `mode_cmd.prepare(...)["_request"]`, not by hand: what a laxer mode opens beyond the start is a separate
  `net allow`, which `mode_cmd.apply_live` sends.

## 6. What is recorded

| Where | What |
|---|---|
| run.json `"mode"` | the record now plus `"started"`, `"changed"`, `"restart"` (texts still pending), `"floor"` |
| run directory `mode-live.json` | `{"mode", "changed", "canary": {"on_read", "on_send"}, "opened": [net allow options]}` (the launcher's canary watch reads it) |
| approvals history | a record of kind `"mode"` (`was`, `mode`, `origin`), answered "set by you (sandbox-ai mode)" |
| start history (`sandbox-ai list --history`) | event `"mode"` with `was`, `to`, `how` ("while it runs" / "with a restart") |
| run timeline / report | session event `"mode"` ("security mode changed by the human: medium -> high (while it runs)"); the report's "Security mode" line says "(was X at the start; changed ...)" |
