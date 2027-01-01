# Review 0.2.92 - area app2, round 3 (the last of the area)

Scope (after r1 and r2): web-r2's class swept through every backend call of the app2 pages. The class is a command's
own refusal printed as JSON with exit 1 and read as the answer. Also covered: a host that answers slowly or not at
all (window-thread calls, background timeouts against the commands' own), the translations of every 0.2.92 text in
de/fi/pl, and the help pages' `sandbox-ai CMD SUB --option` against the CLI's --help after this gate's CLI changes.
Read the code, scanned it with the AST (every json.loads/json_part without a status check, every `sai.host_*` /
`call` outside background(), every background timeout against its inner one), and ran the real CLI in an isolated
HOME/XDG (`mcp attach radare2 gone-1 --json`, `mcp start radare2 --for gone-1 --json`, `git-logins list --json` and
`publish-logins list --json` with a damaged file, `mcp remove nosuch --yes --json`, every help command's --help).
Findings of r1 and r2 are not repeated.

## Fixed

- F1 (medium, web-r2's class, remote parity) projects/sandbox-ai-app/sandbox_ai_app/backend_01_core.py:934
  (mcp_attach). MCP > *Attach to…* on this machine, for a start that refused with nothing to fix (the start deleted
  since the chooser was read: `mcp attach radare2 gone-1 --json` prints `{"ok": false, "error": "nothing named
  gone-1 runs or is kept ...", "code": "refused", "fixes": []}`, exit 1). live_offers() does not raise a plain
  refusal, and json.loads(out) returned it as the answer. The page logged "attached" and showed an empty notice, so
  the refusal looked like success. A host's answer was already checked (status == 0). Now this machine does the
  same: the refusal is the ValueError in its words. Tests: tests/test_review_092_app2_r3.py
  (test_attach_to_a_start_that_refused_says_so_on_this_machine, test_an_attach_that_worked_is_its_answer).
- F2 (low-medium, swallowed failure) backend_01_core.py:1042 (listing), :1060 (git_logins, publish_logins).
  Credentials > Git logins and Publish logins of this machine. When `git-logins list --json` failed (its file
  damaged, or not mode 0600 after a restore: "must be a regular file of yours with mode 0600", exit 1), listing()
  returned [] and the tabs said "none". The page's own catch ("never an empty tab that says none") was never
  reached, while a host's same failure was said. Now listing(strict=True) raises in sandbox-ai's words for these two;
  the other users of listing (choosers in other areas) are unchanged. Tests:
  test_a_git_login_list_that_failed_here_is_an_error_never_none, test_a_git_login_list_that_worked_is_listed,
  test_the_credentials_page_says_a_git_login_list_that_failed.
- F3 (low, wrong output, the class) projects/sandbox-ai-app/sandbox_ai_app/ui_mcp.py:1546 (server_done). MCP >
  *Start…* for a start (`mcp start NAME --for START --json`) refused with nothing to fix (the start gone, a fix that
  cannot be done from here). The message box showed sandbox-ai's JSON line above its reason, and the reason twice
  (out + err). Now it shows the refusal's words once. A failure without JSON is shown as before. Tests:
  test_a_refused_start_of_a_server_is_said_in_words_not_as_json, test_a_failed_stop_without_json_is_said_as_before.
- F4 (low, help vs. app) projects/sandbox-ai-app/sandbox_ai_app/help_sections_02_more_pages.py:1215 and
  lang/fi_help.py, lang/pl_help.py. The Help said "quit with Ctrl+Q". Since app1 r3, Ctrl+Q on the Terminals page
  goes to the terminal and Quit there is Ctrl+Shift+Q. The Help now says so in en/de/fi/pl. Test:
  test_the_help_names_the_quit_key_of_the_terminals_page.

## Checked, no finding

- Every JSON read of the app2 pages and of the backend calls they use: host_json and host_listing (app1 r3's
  own_refusal), checkpoint_json, agents_json (reads `ok`), mcp_live, host_mcp_attach (host),
  host_mcp_update/allow/check/restart/copy (dict or list shapes; their failures print the shared
  `{"ok","error","status"}`, which call() leaves out), llm list/loaded/params/show, folder own, login give, net show,
  secrets list --run, the prompt library, canaries list/log, defaults show, update --all. None reads a refusal as an
  answer apart from F1 and F3.
- Window-thread calls of the app2 pages: host_entries, host_statuses(cached), host_sandbox_paths and
  host_launch_argv read kept state only. Every SSH read runs in background(), and no background timeout is shorter
  than the command it waits for (AST scan).
- Translations: scripts/i18n_coverage.py --check gives 100 % for fi and pl (app, help, tips, tours, labels, web). No
  new 0.2.92 text is English in fi, pl or de (values equal to their key: only product names and command lines).
- Help commands: every `sandbox-ai CMD [SUB] --option` of help_*.py, guide.py and tours.py was run with --help on
  this checkout. No command or option is missing; the hits were prose, or options of a subcommand or of the start.

## Kept (low, with why)

- K1 backend_01_core.py:1042 listing() stays non-strict for vpn_profiles, llm_endpoints and llm_tunnels on this
  machine: their callers are choosers of other areas (wizard, start check, presets, team). Making them raise changes
  those pages. No failing case was found here: `vpn list --json` answers [] with exit 0.
- K2 backend_03_features.py:2136 host_mcp_check of 19 or more selected servers: the command's own timeout
  (60 + 200 s each) exceeds the page's background 3700 s. The page then says it timed out while the check goes on.
  Check all (--all) has 3600 s, inside it.
- K3 board_view_03_images.py:1076 live_done (the Board's live limits): a failure shows standard output before
  standard error. `limits RUN` without --json prints its reason on standard error, and that text is short.

## Out of area (reported, not changed)

- app1: tests/test_round4_hosts.py::test_no_destructive_confirmation_outside_ask_first fails on work/0.2.92 already:
  hosts_page.py:2026 and :2143 have confirm(..., destructive=True) outside ask_first (app1 r2's older-release install).
