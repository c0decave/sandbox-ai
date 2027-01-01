# Review 0.2.92 - area app2, round 1

Scope: desktop app - Files page/editor, Board, Credentials, LLM page, MCP page, Activity/Canaries, settings,
i18n/texts, help pages. Read: mcp_fields (Properties, the limits/variables/folder fields, Release a target), ui_mcp
(Properties, Update, Release, Log in…, the rows' kinds), board_view_04_options (the MCP part's own limits, folder,
variables, Save as the server's defaults…), file_editor (save, save as, in place, read-only, gone, changed), files and
remote free_space, llm_page (clone, remove, remove several), canaries_view and its backend calls. Run: the mcp CLI in an
isolated home (a remote server of a URL added; `mcp list --json`, `mcp set`, `mcp update`, `mcp check`, `mcp allow`,
`mcp restart` on it), the Properties dialog and the board's MCP part offscreen.

## Fixed

- F1 (medium) projects/sandbox-ai-app/sandbox_ai_app/mcp_fields.py:1016 - hand-over K4 of mcp-r1. Properties of a
  remote or endpoint MCP server (`mcp list --json`: kind "remote" or "endpoint": true - Burp's host mode, x64dbg) greyed
  only the network; its limits, "Use the built-in limits", "Use the recommended limits", the folders, the variables and
  the VPN were offered, and OK sent `mcp set r1 --memory=2g`, which sandbox-ai refuses ("it runs no container here, so
  --memory does not apply"). A board's "Save as the server's defaults…" filled the board's limits and variables in, so
  the same refusal followed. Now all of them are greyed with the reason as tooltip, the recommended button is not
  shown, the board's values are not filled in, a required variable no longer blocks OK; OK with nothing to send
  closes. Test: tests/test_review_092_app2_r1.py (test_properties_of_an_endpoint_server_*,
  test_board_values_are_not_made_an_endpoint_servers_defaults).
- F2 (low) projects/sandbox-ai-app/sandbox_ai_app/board_view_04_options.py:609 - the board's MCP part of such a server
  offered "Limits for this board" (`--mcp-limits r1:memory=1g`: an instance of its own with limits nothing holds, mcp-r1
  K1), its /work folder and variables, and "Save as the server's defaults…" (into the refusal of F1). Now the limits
  are greyed with the reason, the folder, variables and Save rows are not shown. Test:
  test_the_boards_mcp_part_of_an_endpoint_server_offers_no_limits.

## Kept (low, with why)

- K1 projects/sandbox-ai-app/sandbox_ai_app/ui_mcp.py:1057 - Release a target… is offered for a remote or endpoint
  server; `mcp allow r1 --allow-tcp 10.0.0.5:80` is refused with the reason ("it has no network of its own - mcp allow
  does not apply"), shown in the dialog. The page's rows carry only the Runs text, which names a remote server but not
  Burp's host mode or x64dbg reliably; greying it needs the list's kind per row (a change of the row shape the other
  pages share) - left for a later round.
- K2 projects/sandbox-ai-app/sandbox_ai_app/canaries_view.py:223 - when `canaries list --json` fails (a host's SSH
  down) the run chooser stays empty and its buttons greyed without a reason; the log read in the same refresh says
  the same failure in the status line, so the cause is shown.
- K3 projects/sandbox-ai-app/sandbox_ai_app/llm_page.py:1669 - Clone… offers NAME-2 from the list last loaded; with the
  host chooser just changed (the list not read yet) the name may be taken there - `llm clone` then refuses it with its
  reason in the status line.
