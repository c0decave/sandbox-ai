# Review of the last 24 hours, part 3: several agents after the fixes; what the human is told (2026-11-28)

Reviewer rev3, branch `review/24h-agents-texts` from `i18n/all` at ac9203a4 (0.2.44). Scope: several agents after the
fixes of 0.2.41 and 0.2.44; the texts, notes, Help and gates of 0.2.23-0.2.44. Every finding is proven by a test in
`tests/test_review24_agents.py` (or the test named), a fixed one as a plain test, a reported one as
`xfail(strict=True, reason="review24 N: ...")`. Nothing here ran real Podman, Bubblewrap, Tor or a model server.

## Findings

| N | Sev. | Kind | Finding | State |
|---|---|---|---|---|
| 1 | medium | security | `team add-member` carried the lead's `--env NAME` (a host variable: a key or token; a session import asks about `--env` as a secret) to every new member - another agent, often of another provider | fixed 21583132 (`--env` in NOT_CARRIED's logins and secrets) |
| 2 | medium | correctness | run.json keeps `--mcp-env SERVER:VAR=VALUE` as `SERVER:VAR`; carried so, the member's start refused it ("give its value") - the member never started | fixed 2a441273 (a value-less form is not carried; `VAR@SECRET` still is) |
| 3 | medium | correctness | `agents list` offered "only with a restart" (and `agents add --restart --dry-run` said would: restart) a companion the restart refuses: Codex, Letta Code, Pi `--with` in a run with `--llm` whose image lacks them | fixed d1e4999d (companion_plan checks the restart's start; refused with the way that works, `--helper`) |
| 4 | low | text | the web's WHY_SINCE was 0.2.36; `sandbox-ai why` is in "Release 0.2.34" (`git show 71ee9914:sandbox/main.py`): a 0.2.34/0.2.35 host was told to update | fixed b3200dd7 |
| 5 | low-medium | correctness | `team add-member --llm SERVER:OTHER` on the lead's LM Studio loads another model unasked; 0.2.41's note says another model there is asked about first (helpers and companions are) | decided: asked first as for helpers (`--yes`, refused without a terminal, a dry run says it); fixed d8d8c343 |
| 6 | low | text | a member with its own `--llm` was told "takes from its lead: ... --llm LEAD'S" (also the JSON `inherited` the app shows) | fixed 1c5f9e72 |
| 7 | low | text | Polish: the run's LLM server was "tego uruchomienia" (start), the glossary's run is przebieg (app and web) | fixed e351053e |
| 8 | low | text | German read as English word for word: "nicht die eigene jeder", "gut endete", "ein Lesen", "und nichts sagte, warum" | fixed a5c7bfac |
| 9 | medium | correctness | the decided rule (only the way past Tor to the `--llm` server is carried) carries what such a way serves: a member of a Tor lead with `--allow-host-port 3000 --vpn-bypass-host-ports` (no `--llm`) gets the port without the bypass; a Tor start refuses that ("Drop them, or accept that with --vpn-bypass-host-ports"), and add-member offers neither | decided: the bypass comes with the lead's ports where the lead has both, said in one line; fixed cf44c9ae |
| 10 | low | text | `--llm-for`'s help: "asked first (--yes for scripts)" - without a terminal the explicit choice is taken and said, no `--yes` needed | fixed 1918ba19 |
| 11 | low | correctness | `agents add --helper --dry-run` (and a start's `--dry-run`) asks the own-provider question on a terminal; `team add-member --dry-run` asks nothing | decided: a dry run never asks, it says the question and its option; fixed d7e0513f |
| 12 | medium | text | since 0.2.43 the answers keep one order and Enter answers with the highlighted main one (the second button on a connection); the Help (4 languages), the Approvals tips (4 languages), README and README_DE said "Enter answers with the first button" | fixed 612c5c47 |
| 13 | low | correctness | "every agent's line says where its model runs" (0.2.41): a companion added while it runs had no `where` in `agents list` | fixed 36bd0d41 |
| 14 | low | test | the matrix's R2 cell stayed xfail after its fix only because its host knew no server "macbook" | fixed 38b857a5 (the cell registers the server; plain test) |
| 15 | low | security | the app's presets (own and passed on) took `--team-member`; sandbox-ai's presets, the project file and a board bundle refuse it | fixed 4b01609e |

Docs: README/README_DE on what a member takes (7156f863), docs/AGENTS_LIVE_API.md (36bd0d41).

## Checked and sound

- `--team-member`: refused in a project file (CONFIG_FORBIDDEN), sandbox-ai's presets (REFUSED), a board bundle
  (INTERNAL_OPTIONS); a member session keeps it (resume, a moved session). What it lifts: another agent's trusted
  project file is read for the member with options only left out (MEMBER_LEFT_OUT, agent_args, other `--AGENT-enable`):
  never wider than the file; and a mode refusal's wording. The web's start form takes options from the logged-in human
  (as the command line).
- NOT_CARRIED otherwise: logins, secrets, `--copy`, the lead agent's own options and parts are not carried; what
  narrows is. A lead of 0.2.22 (no start_options) falls back to its saved options; its project file is read by the
  member itself.
- The own-provider question: asked on a terminal; without one only an explicit choice is taken; `--llm` itself is
  refused in high/paranoid, so a provider beside it is too (and `--llm-for X=provider` has its own rule).
- The decided Codex/Letta/Pi `--with` refusal on a model server names `--helper` (ran it: the launcher's last line).
- Version gates privacy_writes 0.2.24, targets 0.2.25, browser/service 0.2.26, address_by_name 0.2.29,
  again_at_resume 0.2.33: each checked against the release commit's files. RELEASE_FROM_QUESTION_SINCE
  (feature/approvals-rightclick) is (0, 2, 44, 1): set it to the release that merges it.
- `gen_skills.py --check`, `export_web_help.py --check`, test_docs_claims, test_docs_command_lines,
  test_docs_every_option: green. Every new app text of these releases has Polish and Finnish; Add agent… and Add
  member… walked offscreen in de/pl/fi: no English of the app's own (the launcher's reasons stay English).

## Not done, unsure

- Not every release note claim of 0.2.23-0.2.40 was checked against the code; the refusal-wording sweep covered the
  several-agents paths only; Release more, Add a service…, Start its browser now and Settings were not walked
  offscreen.
- Codex `--with` on a model server: Codex's config.toml takes a top-level `profile` key, which might give a companion
  its model without `--profile` - not verified (needs Codex).
- A member of a Tor lead with `--llm` on loopback gets `--vpn-bypass-host-ports` with every `--allow-host-port` of the
  lead (the same reach as the lead, more than "exactly the server's port"); a helper gets none of those ports.
- App tests whose docstrings said "Enter is the first button": fixed 412cfc22.
- `team start --member-llm AGENT=SERVER:OTHER` on LM Studio is not asked about (only `add-member` is); the web's
  Add member… has no own model, so it never meets the question.
- Live only: a member's start with the carried options on real Podman/Tor, LM Studio's unloading, Codex's profile.
