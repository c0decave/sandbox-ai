# Part 4 of 5 of sandbox/webui.py: not a module. webui.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of webui.py.
class Api(ApiChanges, ApiSettings):
    """The actions of the web interface: (method, path pattern) -> handler(match, body) -> JSON. RUNNER is
    hosts.run (tests give their own)."""

    def __init__(self, runner=None, updater=None, statuses=None):
        # (the page in its Debug mode: the command says its notes of what worked too - REQUEST.notes)
        self.runner = runner or (lambda host, args, timeout=120, input=None:
                                 module("hosts").run(host, args, input=input, timeout=timeout,
                                                     notes=getattr(REQUEST, "notes", False) or None))
        # hosts update and hosts list's status (several commands each; tests give their own)
        self.updater = updater or (lambda host, version=None, sudo=None, from_here=False, installation=None, **more:
                                    module("hosts").update(host, version, sudo, from_here=from_here,
                                                           installation_=installation, **more))
        self.statuses = statuses or (lambda names, refresh=False: module("hosts").statuses(names, refresh=refresh))
        self.vendorer = lambda: vendor(out=lambda line: None)  # xterm.js for the terminals (tests give their own)
        # a command of a host fed a file of this machine (an uploaded archive, a file for a sandbox's folder) and one
        # whose standard output is a download: connections of their own (tests give their own)
        self.file_runner = lambda host, args, source, timeout=3600: module("hosts").run_with_file(
            host, args, source, timeout=timeout)
        self.streamer = lambda host, args: subprocess.Popen(
            module("hosts").argv(host, args), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, start_new_session=True)
        self.artex_proxies = None  # ARTEX's consoles behind the login (artex_web_proxy.Proxies: serve() sets it)
        # wrong primary passwords per host: three at once, then 5 s doubling up to 5 minutes (the host's store slows
        # them down too, whatever way they come in)
        self.unlock_limiter = Limiter(free=3, first=5, maximum=300)
        self.approvals_fanout = FanOut(self.host_questions)
        # Every state (open, timed out, allowed, refused): the Approvals page's tabs, read while it is shown.
        self.approvals_all_fanout = FanOut(lambda name: self.host_questions(name, "all"))
        self.starts_fanout = FanOut(self.host_starts)
        self.every_fanout = FanOut(lambda name: self.host_starts(name, every=True))  # list --all: MCP servers too
        # hosts install: at most one per host at a time; the last result of each kept (a page whose request was cut
        # off before the install ended - a browser gives up on an answer after some minutes - asks for it)
        self.install_lock, self.installing, self.installed = threading.Lock(), {}, {}
        # supply-chain check: at most one per host at a time (each reads a whole project, up to minutes)
        self.supply_lock, self.supplying = threading.Lock(), set()
        H = r"/api/hosts/(?P<host>[^/]+)"
        # (method, path, handler, the NEEDS_CONFIRM actions it may need)
        self.routes = [
            ("GET", r"/api/policy", self.policy, ()),
            # xterm.js for the page's terminals (sandbox-ai web vendor): pinned, SHA-512 checked; the page reloads
            ("POST", r"/api/vendor", self.vendor_xterm, ()),
            ("GET", r"/api/approvals", self.all_approvals, ()),
            ("GET", r"/api/approvals/all", self.all_approvals_states, ()),
            ("GET", r"/api/starts", self.all_starts, ()),
            ("GET", r"/api/hosts", self.hosts, ()),
            ("POST", r"/api/hosts", self.add_host, ()),
            # files through the service: how large an upload may be now (its limit, the disk's room), and one that
            # is not needed after all removed (the upload itself is PUT /api/uploads, streamed: Handler.upload)
            ("GET", r"/api/uploads", self.upload_limits, ()),
            ("POST", r"/api/uploads/(?P<id>[^/]+)/drop", self.upload_drop, ()),
            ("GET", r"/api/hosts-status", self.host_statuses, ()),
            ("GET", r"/api/hosts-activity", self.host_activity, ()),
            ("POST", r"/api/hosts-status", lambda params, body: self.host_statuses({"refresh": "1"}, body), ()),
            ("POST", H, self.edit_host, ("host-edit",)),
            ("DELETE", H, self.remove_host, ("host-remove",)),
            ("POST", H + r"/test", self.test_host, ()),
            # what ssh refused, fixed from the page (hosts.review_host_key / trust_host_key / key_state / install_key)
            ("GET", H + r"/host-key", self.host_key_review, ()),
            ("POST", H + r"/host-key", self.host_key_trust, ()),
            ("GET", H + r"/ssh-key", self.ssh_key_state, ()),
            ("POST", H + r"/ssh-key", self.ssh_key_install, ()),
            ("POST", H + r"/ssh-key/unlock", self.ssh_key_unlock, ()),
            ("POST", H + r"/update", self.update_host, ()),
            ("POST", H + r"/install", self.install_host, ("host-install",)),
            ("GET", H + r"/install", self.install_status, ()),
            ("POST", H + r"/uninstall-plan", self.uninstall_plan, ()),  # (read only: the host's --dry-run)
            ("POST", H + r"/uninstall", self.uninstall_host, ("host-uninstall",)),
            # the logins of that host's web interface (sandbox-ai web user): listed and removed here, added or given a
            # new password in a terminal there (kind web-user) - the desktop app's Web interface tab; dead-end R09
            ("GET", H + r"/web-users", self.web_users, ()),
            ("POST", H + r"/web-users/(?P<user>[^/]+)/remove", self.web_user_remove, ("web-user-remove",)),
            ("GET", H + r"/starts", self.starts, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/(?P<action>pause|resume|stop|delete)", self.start_action,
             ("start-stop", "start-delete", "start-restart", "workspace-writable", "mcp-attach", "net-keep",
              "net-allow")),
            ("GET", H + r"/starts/(?P<name>[^/]+)/keep", self.keep_list, ()),
            # what a stopped session's last run released for the run: its Resume offers it again (asked)
            ("GET", H + r"/starts/(?P<name>[^/]+)/again", self.again_list, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/kept", self.kept_list, ()),
            ("GET", H + r"/restart-answers", self.restart_answers, ()),
            # ARTEX's console of a running start (--artex): its address and user; its password only on request (a
            # POST of its own, so a link or a poll never fetches it)
            ("GET", H + r"/starts/(?P<name>[^/]+)/artex", self.artex_console, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/artex/password", self.artex_password, ()),
            # the console opened through this service: a port of its own beside the service's, behind the login
            ("POST", H + r"/starts/(?P<name>[^/]+)/artex/open", self.artex_open, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/rename", self.rename, ()),
            # a session as one self-sufficient file (sandbox-ai board export), and such a file taken in (board import)
            ("POST", H + r"/starts/(?P<name>[^/]+)/export", self.export_bundle, ()),
            ("POST", H + r"/board-import", self.import_bundle, ("board-import",)),
            ("GET", H + r"/starts/(?P<name>[^/]+)/history", self.history, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/why", self.why, ()),  # sandbox-ai why NAME
            # its own logs, read only (sandbox-ai logs NAME --supervisor|--launcher|--mcp-calls --json, logs NAME,
            # approvals history NAME); .../since/END: only what was written after END (the card's Follow)
            ("GET", H + r"/starts/(?P<name>[^/]+)/logs/(?P<log>supervisor|launcher|mcp-calls|summary|approvals)",
             self.start_log, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/logs/(?P<log>supervisor|launcher|mcp-calls)/since/"
                        r"(?P<since>[0-9]{1,15})", self.start_log, ()),
            # a start's agent memory and session files, read only, and its folder as one archive (sandbox-ai session
            # memory|files|export); a file is named as the listing names it (one path segment, encoded)
            ("GET", H + r"/starts/(?P<name>[^/]+)/memory/(?P<source>auto|home|store)", self.session_memory, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/memory/(?P<source>auto|home|store)/(?P<file>[^/]+)",
             self.session_memory, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/session-files", self.session_files, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/session-files/(?P<file>[^/]+)", self.session_files, ()),
            ("GET", H + r"/starts/(?P<name>[^/]+)/session-files/(?P<file>[^/]+)/(?P<full>full)", self.session_files,
             ()),
            # a file marked as a login or key: its text only when confirmed (show-secret-file); POST, so a link
            # cannot show it
            # a search in them (sandbox-ai session files --search there): names by the file manager's patterns, text
            ("POST", H + r"/starts/(?P<name>[^/]+)/session-files-search", self.session_files_search, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/session-files/(?P<file>[^/]+)/secret", self.session_secret_file,
             ("show-secret-file",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/memory/(?P<source>auto|home|store)/(?P<file>[^/]+)/secret",
             self.memory_secret_file, ("show-secret-file",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/session-export", self.session_export,
             ("session-export", "session-export-secrets")),
            # a session's state as a second session there (session duplicate), and an archive of session export
            # taken as a session there (session import: checked first, then confirmed)
            ("POST", H + r"/starts/(?P<name>[^/]+)/session-duplicate", self.session_duplicate,
             ("session-export-secrets", "session-grant-approvals")),
            ("POST", H + r"/session-import", self.session_import, ("session-import", "session-grant-approvals")),
            # a new sandbox with a session's settings, its own HOME and conversation (session new-from: the plan, then
            # --start), and a preset of yours made of them (session preset) - the app's New from this sandbox
            ("POST", H + r"/starts/(?P<name>[^/]+)/new-from", self.session_new_from, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/preset", self.session_preset, ()),
            # a kept session's saved options, and one taken out for its later starts without starting it (session
            # options [--drop-option]) - the app's Allowances revoke of a session's options
            ("GET", H + r"/starts/(?P<name>[^/]+)/options", self.saved_options, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/options", self.saved_options_drop, ()),
            # a sandbox's folder on that host (sandbox-ai folder): what it holds, a file put there from an upload
            # (over one that is there: asked first), what a sandbox wrote made yours again (take ownership)
            ("POST", H + r"/folder-list", self.folder_list, ()),
            ("POST", H + r"/folder-put", self.folder_put, ("file-replace",)),
            ("POST", H + r"/folder-own", self.folder_own, ()),
            # any folder of that host for a chooser of a path there (sandbox-ai folder browse: names only), and a new
            # empty folder made in the folder listed (sandbox-ai folder create)
            ("POST", H + r"/folder-browse", self.folder_browse, ()),
            ("POST", H + r"/folder-make", self.folder_make, ()),
            # a session to another host (or a host's to this machine): where its folders go there, asked of that
            # host (nothing is sent), and the copy or move itself (sandbox-ai session copy|move, relayed from here)
            ("POST", H + r"/starts/(?P<name>[^/]+)/transfer-plan", self.session_transfer_plan, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/transfer-folders", self.session_transfer_folders, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/transfer", self.session_transfer, ("session-transfer",)),
            # the workspace checkpoints of a start (sandbox-ai checkpoint): listed, taken, compared, restored, deleted
            ("GET", H + r"/starts/(?P<name>[^/]+)/checkpoints", self.checkpoints, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/checkpoints", self.take_checkpoint, ()),
            ("GET", H + r"/checkpoints/(?P<id>[^/]+)/diff", self.checkpoint_diff, ()),
            ("GET", H + r"/checkpoints/(?P<id>[^/]+)/restore", self.checkpoint_preview, ()),
            ("POST", H + r"/checkpoints/(?P<id>[^/]+)/restore", self.checkpoint_restore, ("checkpoint-restore",)),
            ("POST", H + r"/checkpoints/(?P<id>[^/]+)/delete", self.checkpoint_delete, ("checkpoint-delete",)),
            ("GET", H + r"/starts/(?P<name>[^/]+)/review", self.review_home, ()),
            ("GET", H + r"/gc", self.gc_preview, ()),
            # the storage check (sandbox-ai gc --check): its plan, of the host or of one start, and an item applied
            ("GET", H + r"/gc/report", self.storage_report, ()),
            ("GET", H + r"/gc/check", self.storage_check, ()),
            ("GET", H + r"/gc/check/(?P<name>[^/]+)", self.storage_check, ()),
            ("POST", H + r"/gc/apply", self.storage_apply, ("storage-apply",)),
            ("GET", H + r"/gc/(?P<days>[^/]+)", self.gc_preview, ()),
            ("POST", H + r"/gc", self.gc, ("gc",)),
            ("POST", H + r"/mcp/(?P<name>[^/]+)/attach", self.mcp_attach, ("mcp-attach", "mcp-restart")),
            # an MCP server (or a helper agent) into a running start now, and out of it (mcp attach|detach --live)
            ("POST", H + r"/starts/(?P<name>[^/]+)/mcp-live", self.mcp_live_attach, ("mcp-attach",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/mcp-live/remove", self.mcp_live_detach, ("mcp-detach",)),
            # Skills, subagents, commands and plugins for the running start (sandbox-ai kits|plugins attach|detach), and
            # its agent started again inside the sandbox (kits restart-agent)
            ("POST", H + r"/starts/(?P<name>[^/]+)/kits-live", self.kits_live_attach, ("kits-attach",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/kits-live/remove", self.kits_live_detach, ("kits-detach",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/agent-restart", self.agent_restart, ("agent-restart",)),
            # more agents for a running start (sandbox-ai agents), a team made of it and its members (team from-session,
            # add-member, remove-member): docs/AGENTS_LIVE_API.md
            ("GET", H + r"/starts/(?P<name>[^/]+)/agents", self.agents_list, ()),
            # what runs for a running start: its agent's container, proxy, VPN, browser, Cairn, services ... (session parts)
            ("GET", H + r"/starts/(?P<name>[^/]+)/parts", self.parts_list, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/agents", self.agents_add, ("agents-add",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/agents/remove", self.agents_remove, ()),
            # the sandbox's own browser for the running start now (sandbox-ai browser start: browser_live.py)
            ("POST", H + r"/starts/(?P<name>[^/]+)/browser", self.browser_start, ("browser-start",)),
            # (its browser ended: what a second one, a resize or an open of a new folder needs first - r8 W8-5)
            ("DELETE", H + r"/starts/(?P<name>[^/]+)/browser", self.browser_stop, ("browser-stop",)),
            # a service beside the running start now, and out again (sandbox-ai service add|remove: service_live.py)
            ("POST", H + r"/starts/(?P<name>[^/]+)/services", self.service_add, ("service-add",)),
            ("POST", H + r"/starts/(?P<name>[^/]+)/services/remove", self.service_remove, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/services/restart", self.service_restart, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/services/files", self.service_files, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/services/logs", self.service_logs, ()),
            ("POST", H + r"/starts/(?P<name>[^/]+)/team", self.team_from_session, ("team-from-session",)),
            ("POST", H + r"/teams/(?P<team>[^/]+)/members", self.team_add_member, ("team-member-add",)),
            ("POST", H + r"/teams/(?P<team>[^/]+)/members/remove", self.team_remove_member, ("team-member-remove",)),
            # out of a start that does not run (stopped, paused): its later starts go without it (mcp detach)
            ("POST", H + r"/starts/(?P<name>[^/]+)/mcp/remove", self.mcp_detach, ("mcp-detach",)),
            ("GET", H + r"/plugins-status", self.plugins_status, ()),
            ("GET", H + r"/approvals", self.approvals, ()),
            ("GET", H + r"/approvals-history", self.approvals_history, ()),
            ("GET", H + r"/approvals-history/(?P<run>[^/]+)", self.approvals_history, ()),
            ("GET", H + r"/remembered", self.remembered, ()),
            ("POST", H + r"/remembered/forget", self.forget, ("approval-forget",)),
            ("POST", H + r"/approvals/(?P<id>[^/]+)", self.answer, ()),
            ("POST", H + r"/approvals/(?P<id>[^/]+)/ask-again", self.ask_again, ()),
            ("POST", H + r"/approvals/(?P<id>[^/]+)/callback", self.login_callback_paste, ()),
            ("POST", H + r"/approvals/(?P<id>[^/]+)/keep", self.approval_keep, ("approval-keep",)),
            ("GET", H + r"/doctor", self.doctor, ()),
            ("GET", H + r"/llm", self.llm, ()),
            ("GET", H + r"/llm/(?P<name>[^/]+)/models", self.llm_models, ()),
            ("GET", H + r"/llm-status", self.llm_status, ()),
            ("GET", H + r"/llm-providers", self.llm_providers, ()),
            # the best tested model and harness per use case, from that host's servers (llm recommend --json)
            ("GET", H + r"/llm-recommend", self.llm_recommend, ()),
            ("GET", H + r"/llm/(?P<name>[^/]+)/status", self.llm_status, ()),
            ("POST", H + r"/llm-models", self.llm_models_of_url, ("llm-insecure",)),
            ("POST", H + r"/llm", self.add_llm, ("llm-insecure", "llm-replace")),
            ("POST", H + r"/llm/(?P<name>[^/]+)/check", self.check_llm, ()),
            # for all hosts: llm share NAME --key-to HOST,...|--no-key, or llm unshare NAME
            ("POST", H + r"/llm/(?P<name>[^/]+)/share", self.share_llm, ("llm-share-key", "llm-unshare")),
            ("DELETE", H + r"/llm/(?P<name>[^/]+)", self.remove_llm, ("llm-remove",)),
            ("GET", H + r"/defaults", self.defaults, ()),
            ("POST", H + r"/defaults", self.set_default, ("defaults-lower",)),
            ("GET", H + r"/net/(?P<name>[^/]+)", self.net_show, ()),
            # what a running start was refused, why, and what to do (sandbox-ai approvals blocked NAME there)
            ("GET", H + r"/blocked/(?P<name>[^/]+)", self.blocked, ()),
            ("POST", H + r"/net/(?P<name>[^/]+)", self.net_change, ("net-allow", "net-keep", "shared-wildcard")),
            ("POST", H + r"/net/(?P<name>[^/]+)/untaint", self.net_untaint, ("net-untaint",)),
            # the kill switch of a running start: sandbox-ai net cut NAME MODE (off lifts it)
            ("POST", H + r"/net/(?P<name>[^/]+)/cut", self.net_cut, ()),
            # whose HTTPS and HTTP a running start's proxy reads the name of first: sandbox-ai net peek
            ("POST", H + r"/net/(?P<name>[^/]+)/peek", self.net_peek, ()),
            # the pause of a running start's writes (repeated privacy refusals) lifted: sandbox-ai net resume-writes
            ("POST", H + r"/net/(?P<name>[^/]+)/resume-writes", self.net_resume_writes, ("net-resume-writes",)),
            # a running start's security mode: shown; changed while it runs or with a restart (sandbox-ai mode there)
            ("GET", H + r"/mode/(?P<name>[^/]+)", self.mode_show, ()),
            ("POST", H + r"/mode/(?P<name>[^/]+)", self.mode_change, ("mode-laxer", "mode-restart")),
            # Pentest Mode of a running start: shown; on (asked first) or off, live, and with a restart for the rest
            ("GET", H + r"/pentest/(?P<name>[^/]+)", self.pentest_show, ()),
            ("POST", H + r"/pentest/(?P<name>[^/]+)", self.pentest_change, ("pentest-mode", "mode-restart")),
            ("GET", H + r"/workspaces/(?P<name>[^/]+)", self.workspaces, ()),
            ("POST", H + r"/workspaces/(?P<name>[^/]+)", self.workspace_add, ("workspace-writable",)),
            ("POST", H + r"/workspaces/(?P<name>[^/]+)/remove", self.workspace_remove, ("workspace-force",)),
            # the devices of that host a start could be given (sandbox-ai devices scan there: read-only)
            ("GET", H + r"/device-scan", self.device_scan, ()),
            ("GET", H + r"/devices/(?P<name>[^/]+)", self.devices, ()),
            ("POST", H + r"/devices/(?P<name>[^/]+)", self.device_add, ("device-add",)),
            ("POST", H + r"/devices/(?P<name>[^/]+)/remove", self.device_remove, ()),
            # build toolchains: that host's store, a running start's, attach (asked first) and detach
            # sandbox-ai install --list --json on that host: what can be installed there (images, MCP servers,
            # toolchains, what presets need), its state and size; the installation itself runs in a terminal
            ("GET", H + r"/install-items", self.install_list, ()),
            ("GET", H + r"/toolchains", self.toolchains, ()),
            ("GET", H + r"/toolchains/(?P<name>[^/]+)", self.run_toolchains, ()),
            ("POST", H + r"/toolchains/(?P<name>[^/]+)", self.toolchain_attach, ("toolchain-add",)),
            ("POST", H + r"/toolchains/(?P<name>[^/]+)/remove", self.toolchain_detach, ("toolchain-force",)),
            ("GET", H + r"/limits/(?P<name>[^/]+)", self.limits, ()),
            ("POST", H + r"/limits/(?P<name>[^/]+)", self.set_limits, ("limits-raise",)),
            ("GET", H + r"/presets", self.presets, ()),
            ("GET", H + r"/models", self.cloud_models, ()),
            ("GET", H + r"/preset-categories", self.preset_categories, ()),
            ("GET", H + r"/vpn", self.vpn_list, ()),
            ("POST", H + r"/vpn", self.vpn_add, ("vpn-socks", "vpn-replace")),
            ("POST", H + r"/vpn/(?P<name>[^/]+)/check", self.vpn_check, ()),
            ("POST", H + r"/vpn/(?P<name>[^/]+)/set", self.vpn_set, ("vpn-replace",)),
            ("DELETE", H + r"/vpn/(?P<name>[^/]+)", self.vpn_remove, ("vpn-remove",)),
            ("GET", H + r"/kits", self.kits, ()),
            ("GET", H + r"/marketplaces", self.marketplaces, ()),
            ("POST", H + r"/kits", self.kit_new, ()),
            ("POST", H + r"/kits/(?P<name>[^/]+)/(?P<action>[a-z-]+)", self.kit_change, ("kit-remove", "kit-add")),
            ("DELETE", H + r"/kits/(?P<name>[^/]+)", self.kit_delete, ("kit-delete",)),
            # what the agents on that host have of their own (sandbox-ai kits host-list), one part, and an import
            ("GET", H + r"/agent-parts", self.agent_parts, ()),
            ("GET", H + r"/agent-parts/(?P<id>[^/]+)", self.agent_part, ()),
            ("POST", H + r"/agent-parts-import", self.agent_parts_import, ("kit-add", "memory-add")),
            ("GET", H + r"/canaries", self.canaries, ()),
            ("GET", H + r"/canaries/(?P<run>[^/]+)", self.canaries, ()),
            # the system monitor: what runs now (sandbox-ai top) and over a window (sandbox-ai stats usage)
            ("GET", H + r"/monitor", self.monitor, ()),
            ("GET", H + r"/monitor/usage/(?P<since>[0-9]{1,3}[mhd])", self.monitor_usage, ()),
            # how much of its allowance each plan login, API key and LLM server has used (sandbox-ai llm limits --json)
            ("GET", H + r"/usage-limits", self.usage_limits, ()),
            # what a start's model requests cost so far, its budgets (sandbox-ai spend run), and a raise of them
            ("GET", H + r"/spend/(?P<name>[^/]+)", self.spend_run, ()),
            ("POST", H + r"/spend/(?P<name>[^/]+)/raise", self.spend_raise, ("spend-raise",)),
            ("POST", H + r"/spend-limit", self.spend_limit, ()),
            ("GET", H + r"/safeguards", self.safeguards, ()),
            # the DNS blocklists you tick (sandbox-ai dns-lists): the catalog with what is ticked, how old each copy is,
            # ticking, loading (slow: it downloads), your exceptions, and what a run asked for that they refused
            ("GET", H + r"/dns-lists", self.dns_lists, ()),
            ("POST", H + r"/dns-lists/enable", self.dns_lists_enable, ()),
            ("POST", H + r"/dns-lists/disable", self.dns_lists_disable, ()),
            ("POST", H + r"/dns-lists/sync", self.dns_lists_sync, ()),
            ("POST", H + r"/dns-lists/mute", self.dns_lists_mute, ()),
            ("POST", H + r"/dns-lists/allow", self.dns_lists_allow, ("dns-lists-allow",)),
            ("POST", H + r"/dns-lists/forget", self.dns_lists_forget, ()),
            ("GET", H + r"/dns-lists/hits/(?P<run>[^/]+)", self.dns_lists_hits, ()),
            # the package guard's host side (sandbox-ai packages): the copy of the known malicious packages and its
            # refresh, a package looked up there, what you allow (asked first; a known malicious one is refused)
            # the prompt library of that host (sandbox-ai prompts): instructions and first prompts, kept and deleted
            ("GET", H + r"/prompts", self.prompts, ()),
            ("POST", H + r"/prompts/show", self.prompt_show, ()),
            ("POST", H + r"/prompts", self.prompt_save, ("prompt-replace",)),
            ("POST", H + r"/prompts/delete", self.prompt_delete, ("prompt-delete",)),
            ("GET", H + r"/packages", self.packages, ()),
            ("POST", H + r"/packages/update", self.packages_update, ()),
            ("POST", H + r"/packages/check", self.packages_check, ()),
            ("POST", H + r"/packages/allow", self.packages_allow, ("package-allow",)),
            ("POST", H + r"/packages/forget", self.packages_forget, ()),
            # what runs changed in files the host runs or trusts (sandbox-ai workspace review): kept or restored per
            # file; the MCP tool definitions pinned per project (sandbox-ai mcp tools): shown, re-pinned, forgotten
            ("GET", H + r"/workspace-review", self.workspace_reviews, ()),
            ("POST", H + r"/workspace-review/keep", self.workspace_review_keep, ()),
            ("POST", H + r"/workspace-review/restore", self.workspace_review_restore, ("workspace-restore",)),
            ("GET", H + r"/mcp-tools", self.mcp_tool_pins, ()),
            ("POST", H + r"/mcp-tools/show", self.mcp_tool_pin, ()),
            ("POST", H + r"/mcp-tools/repin", self.mcp_tool_repin, ("mcp-pin-repin", "mcp-pin-findings")),
            ("POST", H + r"/mcp-tools/forget", self.mcp_tool_forget, ("mcp-pin-forget",)),
            ("GET", H + r"/safeguards/(?P<run>[^/]+)", self.safeguards, ()),
            ("GET", H + r"/secrets", self.secrets, ()),
            ("POST", H + r"/secrets/(?P<name>[^/]+)", self.secret_set, ("secret-replace",)),
            # another name for a secret, in everything that names it; a secret kept on another host as well
            ("POST", H + r"/secrets/(?P<name>[^/]+)/rename", self.secret_rename, ("secret-rename",)),
            ("POST", H + r"/secrets/(?P<name>[^/]+)/send", self.secret_send, ("secret-send", "secret-replace")),
            ("DELETE", H + r"/secrets/(?P<name>[^/]+)", self.secret_delete, ("secret-delete",)),
            # the primary password of the host's private files (secrets status, unlock, lock, password set)
            ("GET", H + r"/vault", self.secrets_protection, ()),
            ("POST", H + r"/vault/unlock", self.secrets_unlock, ()),
            ("POST", H + r"/vault/lock", self.secrets_lock, ()),
            ("POST", H + r"/vault/new", self.secrets_password, ()),
            # project configurations (sandbox-ai wizard trust)
            ("GET", H + r"/projects", self.projects, ()),
            ("POST", H + r"/projects/review", self.project_review, ()),
            ("POST", H + r"/projects/trust", self.project_trust, ("project-trust",)),
            ("POST", H + r"/projects/forget", self.project_forget, ("project-forget",)),
            # the supply-chain check of a project (sandbox-ai supply-chain check): offline; online only confirmed
            ("POST", H + r"/supply-chain", self.supply_chain, ("supply-chain-online",)),
            ("POST", H + r"/rules-check", self.rules_check, ()),
            # MCP servers (sandbox-ai mcp)
            ("GET", H + r"/mcp", self.mcp_list, ()),
            ("POST", H + r"/mcp", self.mcp_add, ("mcp-unsigned", "mcp-writable-mount", "mcp-replace", "mcp-lan",
                                                 "mcp-internet", "mcp-build")),
            ("POST", H + r"/mcp-catalog", self.mcp_catalog, ()),
            # a remote MCP server hosted on the internet (sandbox-ai mcp add NAME --url URL, or a preset): its login
            # follows in a terminal (mcp-login)
            ("POST", H + r"/mcp-remote", self.mcp_add_remote, ("mcp-replace",)),
            # MCP servers of another host copied to this one (sandbox-ai mcp copy, run here: it reaches both)
            ("POST", H + r"/mcp-copy", self.mcp_copy, ("mcp-copy",)),
            ("POST", H + r"/mcp/(?P<name>[^/]+)/start", self.mcp_start, ("mcp-attach", "mcp-restart")),
            ("POST", H + r"/mcp/(?P<name>[^/]+)/stop", self.mcp_stop, ("mcp-stop",)),
            # a server taken out of that host's mcp.json (sandbox-ai mcp remove): stopped, detached, asked first
            ("POST", H + r"/mcp/(?P<name>[^/]+)/remove", self.mcp_remove, ("mcp-remove",)),
            # its running instances restarted in place (sandbox-ai mcp restart NAME [--older]): after an update
            ("POST", H + r"/mcp/(?P<name>[^/]+)/restart", self.mcp_restart, ("mcp-instance-restart",)),
            # a target released for a running server (sandbox-ai mcp allow NAME ... [--keep]), asked first
            ("POST", H + r"/mcp/(?P<name>[^/]+)/allow", self.mcp_allow, ("mcp-allow",)),
            # a server of that host's mcp.json changed for every later start (sandbox-ai mcp set NAME ...): what widens
            # it asked first as mcp add asks it (dead-end round R30)
            ("POST", H + r"/mcp/(?P<name>[^/]+)/set", self.mcp_set, ("mcp-lan", "mcp-internet", "mcp-allow",
                                                                     "mcp-writable-mount", "mcp-stop")),
            # the newer image a server's catalog pins (sandbox-ai mcp update [NAME...]): one server, or all of yours
            ("POST", H + r"/mcp-update", self.mcp_update, ("mcp-update",)),
            # each server started as a start would, asked for its tools, stopped again (sandbox-ai mcp check): changes
            # nothing, so nothing is asked first
            ("POST", H + r"/mcp-check", self.mcp_check, ()),
            # logins and identities (sandbox-ai git-logins, publish-logins, identities): secrets only by name
            # phone notifications (sandbox-ai notify): channels with secret names, never a token
            ("GET", H + r"/notify", self.notify_list, ()),
            ("POST", H + r"/notify", self.notify_add, ("notify-add",)),
            ("POST", H + r"/notify/(?P<name>[^/]+)/remove", self.notify_remove, ("notify-remove",)),
            ("POST", H + r"/notify/(?P<name>[^/]+)/test", self.notify_test, ()),
            ("POST", H + r"/notify-link", self.notify_link, ()),
            # scheduled runs (sandbox-ai schedule): the list, a schedule's history and reports, add, run now, pause,
            # resume, remove and the timer
            ("GET", H + r"/schedules", self.schedules, ()),
            ("POST", H + r"/schedules", self.schedule_add, ("schedule-add",)),
            ("GET", H + r"/schedules/(?P<name>[^/]+)", self.schedule_show, ()),
            ("GET", H + r"/schedules/(?P<name>[^/]+)/history", self.schedule_history, ()),
            ("GET", H + r"/schedules/(?P<name>[^/]+)/report", self.schedule_report, ()),
            ("GET", H + r"/schedules/(?P<name>[^/]+)/report/(?P<run>[^/]+)", self.schedule_report, ()),
            ("POST", H + r"/schedules/(?P<name>[^/]+)/run", self.schedule_run, ()),
            ("POST", H + r"/schedules/(?P<name>[^/]+)/pause", self.schedule_pause, ()),
            ("POST", H + r"/schedules/(?P<name>[^/]+)/resume", self.schedule_resume, ()),
            ("POST", H + r"/schedules/(?P<name>[^/]+)/remove", self.schedule_remove, ("schedule-remove",)),
            ("POST", H + r"/schedules-timer", self.schedule_timer, ("schedule-timer",)),
            ("GET", H + r"/git-logins", self.git_logins, ()),
            ("POST", H + r"/git-logins", self.git_login_add, ("git-login-add", "login-replace")),
            ("POST", H + r"/git-logins/remove", self.git_login_remove, ("login-remove",)),
            ("POST", H + r"/git-logins/edit", self.git_login_edit, ("login-edit",)),
            ("POST", H + r"/publish-logins/(?P<kind>[^/]+)/edit", self.publish_login_edit, ("login-edit",)),
            ("POST", H + r"/git-logins/check", self.git_login_check, ()),
            ("GET", H + r"/publish-logins", self.publish_logins, ()),
            ("GET", H + r"/publish-logins/kinds", self.publish_kinds, ()),
            ("GET", H + r"/login-status", self.login_status, ()),
            # every login of every agent (login --status --json: central, this computer's, setup token, secrets,
            # variables, sessions' - which one a new start gets), and of every host (--all-hosts, asked from here)
            ("GET", H + r"/login-overview", self.login_overview, ()),
            ("GET", r"/api/login-overview", self.all_login_overview, ()),
            # the logins of the sessions (login --status --sessions), and one imported as the central login (login
            # AGENT --from-session NAME --yes --expect FINGERPRINT: only the login that was shown; confirmed)
            ("GET", H + r"/session-logins", self.session_logins, ()),
            ("POST", H + r"/session-logins/import", self.import_session_login, ("login-import",)),
            # an agent login for a sandbox that runs (sandbox-ai login give): the central one, or a session's
            ("POST", H + r"/session-logins/give", self.give_session_login, ("login-give",)),
            # what in a session's HOME wins over its login file (a token in ~/.claude/settings.json "env", an rc
            # file's export): taken out (login give RUN --unshadow), its agent started again
            ("POST", H + r"/session-logins/unshadow", self.unshadow_session_login, ("login-unshadow",)),
            # Claude Code's setup token (login claude --setup-token): kept on standard input, or forgotten
            ("POST", H + r"/claude-setup-token", self.claude_setup_token, ("setup-token-replace", "setup-token-forget")),
            ("POST", H + r"/publish-logins", self.publish_login_add, ("login-replace",)),
            ("POST", H + r"/publish-logins/check", self.publish_login_check, ()),
            ("POST", H + r"/publish-logins/(?P<kind>[^/]+)/remove", self.publish_login_remove, ("login-remove",)),
            ("GET", H + r"/identities", self.identities, ()),
            ("POST", H + r"/identities", self.identity_add, ()),
            ("POST", H + r"/identities-check", self.identity_check, ()),
            ("GET", H + r"/identities/(?P<name>[^/]+)", self.identity_show, ()),
            ("POST", H + r"/identities/(?P<name>[^/]+)", self.identity_set, ()),
            ("POST", H + r"/identities/(?P<name>[^/]+)/(?P<action>login|publish)", self.identity_login,
             ("login-replace",)),
            ("POST", H + r"/identities/(?P<name>[^/]+)/(?P<action>logout|unpublish)", self.identity_logout,
             ("login-remove",)),
            ("DELETE", H + r"/identities/(?P<name>[^/]+)", self.identity_remove, ("login-remove",)),
            # the network kept for later starts, the starts with MCP servers that do not run
            ("POST", H + r"/net/(?P<name>[^/]+)/keep", self.net_keep, ("net-keep",)),
            ("GET", r"/api/starts/all", lambda params, body: self.all_starts(params, body, every=True), ()),
            ("GET", H + r"/starts/all", self.starts_every, ()),
            # what a new start lacks, and what would fix each (the page asks before it opens the start's terminal)
            ("POST", H + r"/fix-plan", self.fix_plan, ()),
            # the same of a kept start's resume or restart (resume NAME --fix-plan)
            ("POST", H + r"/starts/(?P<name>[^/]+)/fix-plan", self.resume_fix_plan, ()),
            # presets and their directories
            ("GET", H + r"/presets/(?P<name>[^/]+)", self.preset_show, ()),
            ("POST", H + r"/presets/(?P<name>[^/]+)/check", self.preset_check, ()),
            ("GET", H + r"/preset-dirs", self.preset_dirs, ()),
            ("POST", H + r"/preset-dirs", self.preset_dir_add, ("defaults-lower",)),
            ("POST", H + r"/preset-dirs/remove", self.preset_dir_remove, ()),
            # one run's canaries
            ("GET", H + r"/canaries/(?P<run>[^/]+)/list", self.canary_list, ()),
            ("POST", H + r"/canaries/(?P<run>[^/]+)/tokens", self.canary_tokens, ("canary-tokens",)),
            ("POST", H + r"/canaries/(?P<run>[^/]+)/resume", self.canary_resume, ("canary-resume",)),
            # a kit, an LLM server, a VPN profile in full
            ("GET", H + r"/kits/(?P<name>[^/]+)", self.kit_show, ()),
            ("GET", H + r"/llm/(?P<name>[^/]+)", self.llm_show, ()),
            ("GET", H + r"/vpn/(?P<name>[^/]+)", self.vpn_show, ()),
            # session bridges (sandbox-ai bridge), run by HOST's sandbox-ai: with --hosts and HOST:NAME it reaches the
            # sessions and bridges of its own hosts over SSH (the page asks the service's machine, "local")
            # the SSH sessions of a run with an SSH proxy (sandbox-ai ssh-keys sessions|replay): listed, and a recording
            # as JSON for the page's player; typing into and ending a session are the app's and the command line's
            ("GET", H + r"/ssh/sessions", self.ssh_sessions, ()),
            ("GET", H + r"/ssh/sessions/(?P<run>[^/]+)", self.ssh_sessions, ()),
            ("GET", H + r"/ssh/recording/(?P<run>[^/]+)/(?P<session>[^/]+)", self.ssh_recording, ()),
            ("POST", H + r"/ssh/sessions/(?P<run>[^/]+)/(?P<session>[^/]+)/end", self.ssh_session_end,
             ("ssh-session-end",)),
            ("POST", H + r"/ssh/sessions/(?P<run>[^/]+)/(?P<session>[^/]+)/type", self.ssh_session_type, ()),
            ("GET", H + r"/bridges", self.bridges, ()),
            ("GET", H + r"/bridges/(?P<id>[^/]+)", self.bridge_show, ()),
            ("POST", H + r"/bridges", self.bridge_add, ("bridge-add",)),
            ("POST", H + r"/bridges/(?P<id>[^/]+)/(?P<action>revoke|resume)", self.bridge_action,
             ("bridge-revoke", "bridge-resume")),
            # logs of a directory or project, the privacy check, the activity
            ("POST", H + r"/logs", self.logs_of, ()),
            ("POST", H + r"/connections", self.connections_of, ()),
            ("POST", H + r"/privacy-check", self.privacy_check, ()),
            ("POST", H + r"/activity", self.activity, ()),
            # the doctor of one backend, the version in full, images, the demo device
            ("GET", H + r"/doctor/(?P<backend>[^/]+)", self.doctor, ()),
            ("GET", H + r"/version", self.version_of, ()),
            # the update mode (sandbox-ai update mode): shown, and changed asked first
            ("GET", H + r"/update-mode", self.update_mode, ()),
            ("POST", H + r"/update-mode", self.update_mode_set, ("update-mode",)),
            # what runs and has an update (sandbox-ai outdated): shown (no network), read again ("refresh"), taken
            # (asked first); the modes mcp_update_mode and toolchain_update_mode (asked first)
            ("GET", H + r"/outdated", self.outdated, ()),
            ("POST", H + r"/outdated", self.outdated_post, ("outdated-update",)),
            ("POST", H + r"/outdated-mode", self.outdated_mode, ("outdated-mode",)),
            ("GET", H + r"/images", self.images, ()),
            ("GET", H + r"/services/ready", self.ready_services, ()),
            ("GET", H + r"/demo-device", self.demo_status, ()),
            ("POST", H + r"/demo-device/start", self.demo_start, ()),
            ("POST", H + r"/demo-device/stop", self.demo_stop, ()),
            # teams of agents (sandbox-ai team; a team starts in a terminal: kind=team-start)
            ("GET", H + r"/teams", self.teams, ()),
            ("GET", H + r"/team-choices", self.team_choices, ()),
            ("GET", H + r"/teams/(?P<name>[^/]+)", self.team_show, ()),
            ("POST", H + r"/teams/(?P<name>[^/]+)/post", self.team_post, ()),
            ("POST", H + r"/teams/(?P<name>[^/]+)/stop", self.team_stop, ("team-stop", "net-keep")),
            ("GET", H + r"/teams/(?P<name>[^/]+)/keep", self.team_keep_list, ()),
            ("DELETE", H + r"/teams/(?P<name>[^/]+)", self.team_delete, ("team-delete",)),
            # the images' extensions and variants (sandbox-ai images; a build runs in a terminal: kind=build)
            ("GET", H + r"/images-history", self.image_history, ()),
            ("POST", H + r"/images-new", self.image_new, ()),
            ("POST", H + r"/images-recipe", self.image_recipe, ()),
            ("GET", H + r"/images/(?P<target>[^/]+)", self.image_show, ()),
            ("GET", H + r"/images/(?P<target>[^/]+)/packages", self.image_packages, ()),
            ("GET", H + r"/images/(?P<target>[^/]+)/history", self.image_history, ()),
            ("POST", H + r"/images/(?P<target>[^/]+)/extend", self.image_extend, ("image-file",)),
            ("POST", H + r"/images/(?P<target>[^/]+)/check", self.image_check, ()),
            ("POST", H + r"/images/(?P<target>[^/]+)/remove", self.image_remove, ("image-remove",)),
        ]

    def dispatch(self, method, path, body):
        for wanted, pattern, handler, _ in self.routes:
            match = re.fullmatch(pattern, path)
            if match and wanted == method:
                params = {k: urllib.parse.unquote(v) for k, v in match.groupdict().items()}
                return handler(params, body if isinstance(body, dict) else {})
        if any(re.fullmatch(pattern, path) for _, pattern, _, _ in self.routes):
            raise Refused(405, "method not allowed")
        raise Refused(404, "no such action", code="no-action")

    def policy(self, params, body):
        """What needs {"confirm": true} (NEEDS_CONFIRM) and the order of protection the defaults are compared in:
        the page builds its confirmations from this, the service checks the same."""
        return {"confirm": dict(NEEDS_CONFIRM), "order": {"mode": list(MODE_ORDER),
                                                           "telemetry": list(TELEMETRY_ORDER)},
                "defaults": {"mode": DEFAULT_MODE, "telemetry": DEFAULT_TELEMETRY},
                # what a capability of a service (--service ...,cap=) allows: the question of its add names it
                "capabilities": {cap: module("services").cap_meaning(cap)
                                 for cap in (*module("services").CAPABILITIES, "ALL")}}

    def run(self, host, args, timeout=120, input=None):
        older = newer_needed(host_name(host), args, self.runner)  # an option that host's sandbox-ai does not know
        if older:
            raise older
        try:
            status, out, err = self.runner(host_name(host), list(args), timeout=timeout, input=input)
        except ValueError as exc:  # hosts.run: no such host, or hosts.json cannot be read
            hosts_file()
            missing = "no host" in str(exc)
            raise Refused(404 if missing else 400, printable(exc)[:600], code="no-host" if missing else None,
                          params={"host": host} if missing else None) from None
        older = too_old_said(host, args, status, err)
        if older:
            older.said = str(err or "")  # (what its parser refused: Api.answered leaves out just that)
            raise older
        # A sandbox a canary paused (fixes.canary_gate's refusal, as words or in a --json answer): whatever the route
        # reads of this command - output, JSON, a live refusal - it is the page's own question, canary-paused, and
        # never an answer shown as text (audit r5, U1/U2: the one place every command of the service passes).
        if status != 0:
            said = CANARY_SAID.search(str(err or "")) or CANARY_SAID.search(str(out or ""))
            if said:
                raise self.failed(host, args, status, "", said.string[max(0, said.start() - 200):])
        return status, out, err

    def answered(self, read, host, args, *rest, **more):
        """READ(host, args, ...) - a restart's JSON (json_of, mode_json, agents_json) - with the answers of its
        questions among ARGS (answer_kind) only where HOST's sandbox-ai takes them (bug class B2): a host known to be
        older (answers_left_out) gets the restart without them, one whose version is not known and whose parser
        refuses them (host-too-old: nothing ran) gets it again without them. Either way the answer says it ("older")."""
        host = host_name(host)
        left = answers_left_out(host, args, self.runner)
        sent = [word for word in args if word not in left]
        try:
            found = read(host, sent, *rest, **more)
        except Refused as exc:
            refused = re.search(r"unrecognized arguments: ([^\n]*)", getattr(exc, "said", ""))
            named = set(refused[1].split()) if refused else set()
            retry = [word for word in sent if not answer_kind(word) or (named and word not in named)]
            if exc.code != "host-too-old" or retry == sent:
                raise
            left, sent = left + [word for word in sent if word not in retry], retry
            found = read(host, sent, *rest, **more)
        if left and isinstance(found, dict):
            found = {**found, "older": older_note(host, left)}
        return found

    @staticmethod
    def failed(host, args, status, out, err):
        """The refusal of a sandbox-ai command that failed on HOST: its words, and the code of why (SSH itself
        failed: unreachable - a changed host key, a refused key and a host without sandbox-ai each with a code of
        their own and hosts.ssh_failure's short words, so the page offers the fix; no answer in time; else the
        command's own failure, coded by what it said where the page has a fix for it: failure_code)."""
        hosts = module("hosts")
        params = {"host": host, "command": f"sandbox-ai {args[0]}", "status": status}
        if host != hosts.LOCAL:
            problem, text = hosts.ssh_failure(host, status, out, err)
            if problem:
                return Refused(502, text, code=problem, params=params)
        code = "host-unreachable" if status == 255 and host != hosts.LOCAL else "timeout" if status == 124 \
            else "command-failed"
        said = (err or out).strip()
        found = failure_code(args, status, said, host) if code == "command-failed" else None
        if found:
            code, more = found
            # (fix-there: the refusal without its lines to copy - the page runs them in a terminal of that host)
            said = more.pop("said", said)
            http = more.pop("http", 502)
            params = {**params, **more}
            if http != 502:  # (the page's own words for it, and its fix: never the command's line to type)
                return Refused(http, printable(said[-600:]), code=code, params=params)
        return Refused(502, f"sandbox-ai {args[0]} on {host}: exit status {status}: "
                            f"{printable(said[-600:])}", code=code, params=params)

    def json_of(self, host, args, timeout=120, ok=None, input=None, refusal=None):
        """The JSON the command printed. OK: the exit statuses that count as an answer (None: any status whose
        output is JSON, as most commands print their JSON whatever the outcome); another one is a failure, with what
        it said on stderr, even when it printed JSON (an empty list that would read as "nothing found"). REFUSAL
        (status, out, err): the caller's own reading of that failure (a Refused, or None for the usual one)."""
        status, out, err = self.run(host, args, timeout, input)
        if ok is not None and status not in ok:
            raise (refusal(status, out, err) if refusal else None) or self.failed(host, args, status, out, err)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(host, args, status, out, err) from None
        return found

    def done(self, host, args, timeout=120, input=None, refusal=None):
        """{"output"} of a sandbox-ai command that succeeded on HOST, and its "warnings" (launcher_warnings) when it
        said any: a host path you chose with a risk is given, and the page shows what it means. REFUSAL (status, out,
        err): the caller's own reading of a failure (a Refused, or None for the usual one)."""
        status, out, err = self.run(host, args, timeout, input)
        if status != 0:
            raise (refusal(status, out, err) if refusal else None) or self.failed(host, args, status, out, err)
        result = {"output": printable(out.strip()[-4000:])}
        said = launcher_warnings(f"{err}\n{out}")
        if said:
            result["warnings"] = said
        return result

    # hosts (the list lives on the machine of the service)
    def hosts(self, params, body):
        try:
            return module("hosts").entries()
        except (OSError, ValueError) as exc:
            raise hosts_unreadable(exc) from None

    def host_statuses(self, params, body):
        """{name: {"version", "kind", "available", "update", "error", ...} or null}: each host's sandbox-ai and
        whether an update is there, as hosts list finds it (kept 10 minutes; ?refresh=1 asks again)."""
        names = sorted(hosts_file())
        try:
            found = self.statuses(names, refresh=params.get("refresh") == "1") if names else {}
        except (OSError, ValueError) as exc:
            raise hosts_unreadable(exc) from None
        return {name: ({key: value for key, value in info.items() if key not in ("ssh", "port")} if info else None)
                for name, info in found.items()}

    def add_host(self, params, body):
        hosts = module("hosts")
        name = body.get("name")
        entry = {key: body[key] for key in ("ssh", "port", "identity", "description", "command", "update_sudo")
                 if body.get(key) not in (None, "")}
        with hosts_locked():
            current = hosts_file()
            try:
                checked = hosts.check(name, entry)
                if name in current:
                    raise ValueError(f"host {name} exists")
            except ValueError as exc:
                raise Refused(400, printable(exc)) from None
            identity_file(checked.get("identity"))
            hosts.save({**current, name: checked})
        self.forget_host(name)
        # A key file others can read (ssh refuses it): made private now, and then whether the host answers.
        fixed, warnings = hosts.protect_keys(checked)
        result = {"name": name, **checked, "fixed": fixed, "warnings": warnings}
        if fixed:
            status, out, err = self.run(name, ["--version"], 30)
            result["connection"] = {"ok": status == 0, "version": out.strip() if status == 0 else None,
                                    "error": None if status == 0 else hosts.failure(status, out, err)}
        return result

    def remove_host(self, params, body):
        hosts = module("hosts")
        notes = []
        current = hosts_file()
        if params["host"] in current:
            confirmed(body, "host-remove", f"{params['host']} ({current[params['host']]['ssh']})")
            with contextlib.suppress(Exception):  # a shared LLM server's copy (and key) leaves that host first
                shares = hosts.llm_shares() if hasattr(hosts, "llm_shares") else None
                if shares is not None:
                    shares.host_leaving(params["host"], notes.append)
        with hosts_locked():
            current = hosts_file()
            if params["host"] not in current:
                raise Refused(404, "no such host", code="no-host", params={"host": params["host"]})
            confirmed(body, "host-remove", f"{params['host']} ({current[params['host']]['ssh']})")
            removed = current.pop(params["host"])
            hosts.save(current)
        hosts.forget_status(params["host"])
        self.forget_host(params["host"])
        with contextlib.suppress(Exception):  # its shared SSH connection would serve commands for a minute more
            getattr(hosts, "stop_master", lambda entry: None)(removed)
        return {"removed": params["host"], **({"notes": [printable(n)[:600] for n in notes]} if notes else {})}

    def forget_host(self, name):
        """What the fan-outs keep of NAME (its questions, its starts): it was added, changed or removed."""
        self.approvals_fanout.forget(name)
        self.approvals_all_fanout.forget(name)
        self.starts_fanout.forget(name)

    def edit_host(self, params, body):
        """A host's settings changed (hosts.json on the machine of the service, as `sandbox-ai hosts add` writes
        it): what BODY gives replaces that setting ("" or null: left out, for identity, command and the
        description), checked as hosts.check does; the name stays. A change of where or how the commands run (ssh,
        port, identity, command, update_sudo) needs {"confirm": true}; the key is a regular file below the HOME of
        the service's user. Read, changed and written under the lock of hosts.json."""
        hosts = module("hosts")
        name = params["host"]
        fields = ("ssh", "port", "identity", "description", "command", "update_sudo")
        if set(body) - {*fields, "confirm"}:
            raise Refused(400, "a host has ssh, port, identity, description, command and update_sudo")
        with hosts_locked():
            current = hosts_file()
            if name not in current:
                raise Refused(404, "no such host", code="no-host", params={"host": name})
            before = current[name]
            changed = dict(before)
            for key in fields:
                if key not in body:
                    continue
                if body[key] in (None, "") and key in ("identity", "command", "description"):
                    changed.pop(key, None)
                else:
                    changed[key] = body[key]
            try:
                checked = hosts.check(name, changed)
            except ValueError as exc:
                raise Refused(400, printable(exc)) from None
            if checked.get("identity") != before.get("identity"):
                identity_file(checked.get("identity"))
            moved = [key for key in ("ssh", "port", "identity", "command", "update_sudo")
                     if before.get(key) != checked.get(key)]
            if moved:
                confirmed(body, "host-edit", f"{name}: " + ", ".join(
                    f"{key} {json.dumps(before.get(key))} -> {json.dumps(checked.get(key))}" for key in moved))
            current[name] = checked
            hosts.save(current)
        if moved:
            hosts.forget_status(name)
            self.forget_host(name)
            with contextlib.suppress(Exception):  # its shared connection was made for what the entry said before
                getattr(hosts, "stop_master", lambda entry: None)(before)
        fixed, warnings = hosts.protect_keys(checked)
        return {"name": name, **checked, "fixed": fixed, "warnings": warnings}

    def test_host(self, params, body):
        """As `sandbox-ai hosts test`: whether the host answers, its sandbox-ai version and its doctor; a key file
        others can read is made private first ("fixed"), and once more when ssh still refuses one as too open."""
        hosts = module("hosts")
        name = host_name(params["host"])
        local = name == hosts.LOCAL
        result = {"name": name, "ssh": None if local else False, "version": None, "doctor": None, "error": None,
                  "fixed": [], "warnings": []}
        entry = None if local else hosts_file().get(name)
        if entry:
            result["fixed"], result["warnings"] = hosts.protect_keys(entry)
        status, out, err = self.run(name, ["--version"], 30)
        if entry and status != 0 and hosts.TOO_OPEN.search(err or ""):
            more, warnings = hosts.protect_keys(entry, err)
            result["fixed"] += more
            result["warnings"] += [warning for warning in warnings if warning not in result["warnings"]]
            if more:
                status, out, err = self.run(name, ["--version"], 30)
        if status != 0:
            if local:
                result["error"] = printable((err or out).strip()[-500:]) or f"exit status {status}"
            else:  # (short, and what it is: the page offers the fix for "problem" - trust the key, set the key up)
                result["problem"], result["error"] = hosts.ssh_failure(name, status, out, err)
            return result
        result["ssh"], result["version"] = (None if local else True), out.strip()
        try:
            result["doctor"] = self.doctor_of(name, 90)
        except Refused as exc:
            result["error"] = str(exc)
        return result

    def remote_host(self, params):
        """The name of the host of PARAMS when it is another machine with an entry (what the SSH fixes are for)."""
        hosts = module("hosts")
        name = host_name(params["host"])
        if name == hosts.LOCAL:
            raise Refused(400, "this machine is not reached over SSH")
        if name not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": name})
        return hosts, name

    def ssh_fix(self, name, work):
        """WORK() of hosts.py's SSH fixes for host NAME: what it refuses (ValueError) or cannot run (ssh missing, no
        answer in time) as a refusal in its words; then the host's kept status and versions are forgotten."""
        import subprocess
        try:
            found = work()
        except ValueError as exc:
            wrong = re.search(r"wrong (?:password|passphrase)", str(exc))
            raise Refused(403 if wrong else 502, printable(str(exc))[:600], code="ssh-secret-wrong" if wrong else None,
                          params={"host": name} if wrong else None) from None
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Refused(502, f"{name}: {printable(str(exc))[:300]}", code="host-unreachable",
                          params={"host": name}) from None
        with contextlib.suppress(Exception):
            module("hosts").forget_status(name)
        self.forget_host(name)
        return found

    def host_key_review(self, params, body):
        """What the human decides on when the host's key changed (hosts.review_host_key): {"name", "host", "old":
        [the keys known for it], "new": [{"type", "fingerprint"}], "known"}. Nothing logs in there."""
        hosts, name = self.remote_host(params)
        return self.ssh_fix(name, lambda: hosts.review_host_key(name))

    def host_key_trust(self, params, body):
        """Trust the key the host shows now, for that host only (hosts.trust_host_key: sandbox-ai's own known_hosts):
        "seen" - the fingerprints the review showed - is the human's yes; another key shown now: nothing trusted."""
        hosts, name = self.remote_host(params)
        seen = body.get("seen")
        if not (isinstance(seen, list) and seen and len(seen) <= 16
                and all(isinstance(item, str) and re.fullmatch(r"[A-Za-z0-9+/=:]{8,100}", item) for item in seen)):
            raise Refused(400, "seen: the fingerprints the review showed")
        return self.ssh_fix(name, lambda: hosts.trust_host_key(name, seen))

    def ssh_key_state(self, params, body):
        """How the host's key stands here (hosts.key_state): {"identity", "locked", "public"}."""
        hosts, name = self.remote_host(params)
        return self.ssh_fix(name, lambda: hosts.key_state(name))

    @staticmethod
    def ssh_secret(body, key):
        value = body.get(key)
        if not (isinstance(value, str) and value and len(value) <= 1024 and "\n" not in value and "\x00" not in value):
            raise Refused(400, f"{key}: one line of text")
        return value

    def ssh_key_install(self, params, body):
        """Key login on the host (hosts.install_key, as ssh-copy-id): this machine's key into its authorized_keys
        over one login with the user's "password" there (in the request's body only: used once, never kept or
        logged); "create": make ~/.ssh/id_ed25519 when this machine has no key for it."""
        hosts, name = self.remote_host(params)
        password = self.ssh_secret(body, "password")
        key = self.ssh_fix(name, lambda: hosts.install_key(name, password, create=body.get("create") is True))
        return {"name": name, "identity": printable(str(key))}

    def ssh_key_unlock(self, params, body):
        """The host's key into the ssh-agent with its "passphrase" (hosts.add_to_agent; used once, never kept)."""
        hosts, name = self.remote_host(params)
        passphrase = self.ssh_secret(body, "passphrase")
        key = (self.ssh_fix(name, lambda: hosts.key_state(name)) or {}).get("identity")
        if not key:
            raise Refused(409, f"no key file here for {name}")
        self.ssh_fix(name, lambda: hosts.add_to_agent(key, passphrase))
        return {"name": name, "identity": printable(str(key))}

    def vendor_xterm(self, params, body):
        """As `sandbox-ai web vendor`: xterm.js and its fit add-on into the service's vendor folder (each download
        checked against its pinned SHA-512), so that the page has terminals after a reload. The page's button is the
        question: the pinned files weaken nothing (sandbox-ai web vendor does the same)."""
        if vendored():
            return {"terminals": True, "changed": False}
        import tarfile
        try:
            self.vendorer()
        except (OSError, ValueError, tarfile.TarError) as exc:
            raise Refused(502, f"xterm.js could not be fetched: {printable(exc)[:300]}", code="vendor-failed",
                          params={"error": printable(exc)[:300]}) from None
        return {"terminals": vendored(), "changed": True}

    def update_host(self, params, body):
        """As `sandbox-ai hosts update NAME`: the host's own signed update, old -> new version. {"sudo": true}
        runs it as sudo -n (a system installation); when sudo wants a password, "needs_password" says so and the
        page opens a terminal (kind=update), where sudo asks."""
        name = host_name(params["host"])
        sudo, version, from_here = body.get("sudo"), body.get("version"), body.get("from_here", False)
        # {"fix": "checkout"}: a checkout too old to pull itself, pulled and installed there (the answer's "fix"; r8
        # W8-8 - it was a line to type there); "from-here" is from_here's own way (asked as an install)
        fix = body.get("fix")
        if fix not in (None, "checkout"):
            raise Refused(400, "fix is checkout (or from_here: true)")
        which = body.get("installation") or None  # (a host with the user's own and a system one: which)
        if which not in (None, "user", "system"):
            raise Refused(400, "installation is user or system (or null: the one the host's commands run)")
        chosen = {"installation": which} if which else {}
        # {"allow_downgrade": true}: a release older than the installed one taken too (hosts update --allow-downgrade)
        # - once the human chose it after the answer's "fix": "downgrade" (review 092 web r2, F8: it was a line to copy)
        downgrade = body.get("allow_downgrade", False)
        if downgrade not in (True, False):
            raise Refused(400, "allow_downgrade is true or false")
        if sudo not in (None, True, False):
            raise Refused(400, "sudo is true, false or null (the host's setting)")
        if from_here not in (True, False):
            raise Refused(400, "from_here is true or false")
        hosts = module("hosts")
        if version is not None and not (isinstance(version, str) and hosts.VERSION.fullmatch(version)):
            raise Refused(400, "version is X.Y.Z", code="bad-version")
        if from_here:
            # this machine's copy onto the host, as hosts install --from-here does: asked first like an install
            if name == hosts.LOCAL:
                raise Refused(400, "this machine updates with: sandbox-ai update")
            if version is not None or downgrade:
                raise Refused(400, "from_here installs this machine's version; version and allow_downgrade are for the "
                                   "signed release")
            entry = hosts_file().get(name)
            if entry is None:
                raise Refused(404, "no such host", code="no-host", params={"host": name})
            target = f"{entry.get('ssh')}{':' + str(entry['port']) if entry.get('port') not in (None, 22) else ''}"
            confirmed(body, "host-install", f"{name} ({target}): this machine's sandbox-ai, as the installation it "
                                            "has there (the user's own or the system's)")
            with self.install_lock:
                if name in self.installing:
                    raise Refused(409, f"sandbox-ai is being installed on {name}: wait for its end",
                                  code="busy", params={"host": name})
                self.installing[name] = time.monotonic()
            try:
                return self.updater(name, None, sudo, from_here=True, **chosen)
            except ValueError as exc:
                raise Refused(400, printable(exc)) from None
            finally:
                with self.install_lock:
                    self.installing.pop(name, None)
        if fix:
            confirmed(body, "host-install", f"{name}: git pull --ff-only in its checkout, then ./install.sh --from .")
            chosen["fix"] = True
        if downgrade:
            confirmed(body, "host-install", f"{name}: {f'the release {version}' if version else 'the newest release'}, "
                                            "although it is older than the installed one")
            chosen["allow_downgrade"] = True
        try:
            return self.updater(name, version, sudo, **chosen)
        except ValueError as exc:
            if name != hosts.LOCAL:
                hosts_file()  # a damaged hosts.json: that, as a 500 with why
            raise Refused(404 if "no host" in str(exc) else 400, printable(exc)) from None

    def uninstall_choice(self, params, values):
        """(host, the hosts.uninstall options) of a request: installation user|system (or none: the only one), purge,
        secrets, mcp_data (booleans; the last two with purge), stop_running, remove."""
        hosts = module("hosts")
        name = host_name(params["host"])
        if name == hosts.LOCAL:
            raise Refused(400, "this machine's sandbox-ai is the one this service runs from: remove it in a terminal "
                               "there with sandbox-ai uninstall")
        if name not in hosts_file():
            raise Refused(404, "no such host", code="no-host", params={"host": name})
        which = values.get("installation") or None
        if which not in (None, "user", "system"):
            raise Refused(400, "installation is user or system")
        flags = {}
        for key in ("purge", "secrets", "mcp_data", "stop_running", "remove"):
            value = values.get(key, False)
            if value in ("1", "true"):
                value = True
            elif value in ("0", "false", ""):
                value = False
            if value not in (True, False):
                raise Refused(400, f"{key} is true or false")
            flags[key] = value
        if (flags["secrets"] or flags["mcp_data"]) and not flags["purge"]:
            raise Refused(400, "secrets and mcp_data go with purge")
        return name, which, flags

    def uninstall_result(self, name, args):
        """The JSON `sandbox-ai hosts uninstall ...` (ARGS) printed here (it reaches the host over SSH)."""
        status, out, err = self.run(module("hosts").LOCAL, args, install_route_timeout())
        try:
            result = json.loads(out)
        except (ValueError, RecursionError):
            result = None
        if not isinstance(result, dict):  # refused before it began (two installations and none chosen, no host)
            raise Refused(400 if status in (1, 2) else 502, printable((err or out).strip()[-600:])
                          or f"sandbox-ai hosts uninstall {name}: exit status {status}")
        return result

    def uninstall_plan(self, params, body):
        """What `sandbox-ai uninstall` would remove on the host (its own table: --dry-run there), for the question
        before the uninstall: {"plan", "installation", "sudo", "error"} ({installation, purge, secrets, mcp_data}:
        as the uninstall's); nothing is removed."""
        name, which, flags = self.uninstall_choice(params, body)
        return self.uninstall_result(name, uninstall_argv(name, which, flags, dry_run=True))

    def web_users(self, params, body):
        """[{"name", "since", "totp"}] of `sandbox-ai web user list` on that host (a line that is no login is left
        out)."""
        status, out, err = self.run(params["host"], ["web", "user", "list"], 60)
        if status != 0:
            raise self.failed(params["host"], ["web", "user", "list"], status, out, err)
        found = []
        for line in out.splitlines():
            name, _, since = line.strip().partition("  since ")
            since, _, flag = since.partition("  (")
            if USER_NAME.fullmatch(name) and since:
                found.append({"name": name, "since": printable(since.strip())[:40], "totp": not flag.startswith("no TOTP")})
        return found

    def web_user_remove(self, params, body):
        """sandbox-ai web user remove USER on that host (asked first: web-user-remove)."""
        user = params["user"]
        if not USER_NAME.fullmatch(user):
            raise Refused(400, "a login's name is 1-32 lower-case letters, digits, '_', '.' or '-', starting with a letter",
                          code="bad-name")
        confirmed(body, "web-user-remove", user)
        return self.done(params["host"], ["web", "user", "remove", user], 60)

    def uninstall_host(self, params, body):
        """As `sandbox-ai hosts uninstall NAME --yes --json`, run by the local sandbox-ai: the installation chosen
        removed there by its own sandbox-ai uninstall (sudo -n for a system one; when sudo wants a password,
        "needs_password" says so and the page opens a terminal, kind=uninstall). Asked first (host-uninstall),
        naming the host and what goes."""
        name, which, flags = self.uninstall_choice(params, body)
        confirmed(body, "host-uninstall", f"{name}: the {which or 'only'} installation"
                  + (", with the SSH user's data" if flags["purge"] else "")
                  + (", its secrets and logins" if flags["secrets"] else ""))
        with self.install_lock:
            if name in self.installing:
                raise Refused(409, f"sandbox-ai is being installed on {name}: wait for its end", code="busy",
                              params={"host": name})
            self.installing[name] = time.monotonic()
        try:
            return self.uninstall_result(name, uninstall_argv(name, which, flags))
        finally:
            with self.install_lock:
                self.installing.pop(name, None)
            self.forget_host(name)

    def install_host(self, params, body):
        """As `sandbox-ai hosts install NAME --json`, run by the local sandbox-ai (it reaches the host over SSH):
        {"name", "before", "after", "changed", "mode", "prefix", "sudo", "root", "source", "error",
        "needs_password", "output", "notes"}. Asked first (host-install), naming the host and how; when sudo there
        wants a password, "needs_password" says so and the page offers a terminal (kind=install), where it asks."""
        hosts = module("hosts")
        name = host_name(params["host"])
        if name == hosts.LOCAL:
            raise Refused(400, "this machine installs with install.sh itself (and updates with: sandbox-ai update)")
        expected = body.get("expected")
        choice = install_choice({key: value for key, value in body.items() if key != "expected"})
        entry = hosts_file().get(name)
        if entry is None:
            raise Refused(404, "no such host", code="no-host", params={"host": name})
        # where it goes, as the question named it: an entry changed meanwhile (another page, the command line) is not
        # what was confirmed
        target = f"{entry.get('ssh')}{':' + str(entry['port']) if entry.get('port') not in (None, 22) else ''}"
        if expected is not None:
            if not (isinstance(expected, dict) and set(expected) <= {"ssh", "port"}):
                raise Refused(400, "expected is {ssh, port}: the host's SSH target as the question named it")
            if expected.get("ssh") != entry.get("ssh") or (expected.get("port") or 22) != (entry.get("port") or 22):
                raise Refused(409, f"{name} is reached at {target} now, not as the question said: nothing was "
                                   "installed; ask again", code="changed-meanwhile", params={"host": name})
        confirmed(body, "host-install", f"{name} ({target}): {install_words(choice, entry)}")
        with self.install_lock:
            if name in self.installing:
                since = round(time.monotonic() - self.installing[name])
                raise Refused(409, f"sandbox-ai is being installed on {name} (for {since} s): wait for its end",
                              code="busy", params={"host": name})
            self.installing[name] = time.monotonic()
        result, error = None, None
        try:
            status, out, err = self.run(hosts.LOCAL, install_argv(name, choice), install_route_timeout())
            try:
                result = json.loads(out)
            except (ValueError, RecursionError):
                result = None
            if not isinstance(result, dict):
                result = None
                raise Refused(502, f"sandbox-ai hosts install {name}: exit status {status}: "
                                   f"{printable((err or out).strip()[-600:])}", code="command-failed",
                              params={"command": "sandbox-ai hosts install", "host": name, "status": status})
        except Refused as exc:
            error = str(exc)
            raise
        finally:
            with self.install_lock:
                self.installing.pop(name, None)
                self.installed[name] = {"result": result, "error": error, "ended": time.time(), "choice": choice}
            self.forget_host(name)
        return result

    def install_status(self, params, body):
        """Whether sandbox-ai is being installed on the host now ({"running": true, "seconds": how long}) and how
        its last install here ended ({"last": {"result", "error", "ago", "choice"}} or null): for a page whose own
        request was cut off, or that was opened meanwhile."""
        name = host_name(params["host"])
        with self.install_lock:
            started, last = self.installing.get(name), self.installed.get(name)
        return {"running": started is not None,
                "seconds": round(time.monotonic() - started) if started is not None else None,
                "last": None if last is None else {"result": last["result"], "error": last["error"],
                                                   "ago": round(max(0.0, time.time() - last["ended"])),
                                                   "choice": last["choice"]}}

    # starts and sessions
    def starts(self, params, body):
        return self.json_of(params["host"], ["list", "--json"])

    def host_starts(self, name, every=False):
        listed = self.json_of(name, ["list", *(["--all"] if every else []), "--json"], STARTS_HOST_SECONDS)
        if not isinstance(listed, list):
            raise Refused(502, f"sandbox-ai list on {name}: not a list of starts", code="answer-unreadable",
                          params={"command": "sandbox-ai list", "host": name})
        return [entry for entry in listed if isinstance(entry, dict)]

    def starts_every(self, params, body):
        """sandbox-ai list --all --json: the starts and the MCP servers that do not run."""
        return self.json_of(params["host"], ["list", "--all", "--json"])

    def all_starts(self, params, body, every=False):
        """The starts of every host, asked at once (at most one request in flight per host; a host still asking
        is given with its last list and how old that is): {"starts": [{"host", ...}], "errors": {host: why},
        "problems": {host: the refusal's code, where it has one - the page offers its fix},
        "seen": {host: when its list was read, Unix time}, "age": {host: seconds since then, by the service's
        clock: the page counts on from when it got the answer, never comparing its clock with the service's},
        "asking": [hosts still being asked]}."""
        names, errors = host_names()
        found = (self.every_fanout if every else self.starts_fanout).gather(names, STARTS_HOST_SECONDS)
        starts, seen, age, asking, problems = [], {}, {}, [], {}
        for name in names:
            info = found[name]
            if info.get("asking"):
                asking.append(name)
            if "error" in info:
                errors[name] = info["error"]
                if info.get("code"):
                    problems[name] = info["code"]
            else:
                starts += [{**entry, "host": name} for entry in info["result"]]
            if info.get("seen") is not None:
                seen[name] = round(info["seen"], 3)
                age[name] = round(info["age"], 3)
        return {"starts": starts, "errors": errors, "problems": problems, "seen": seen, "age": age, "asking": asking}

    def host_activity(self, params, body):
        """{host: {"starts", "running", "questions", "age"}} from what the fan-outs keep (GET /api/starts and the
        page's poll of GET /api/approvals): nothing is asked for it. null where nothing is known yet (or the last try
        failed); age: seconds since the older of the two was read."""
        names, _ = host_names()
        found = {}
        for name in names:
            starts, questions = self.starts_fanout.cached(name), self.approvals_fanout.cached(name)
            listed = starts.get("result") if starts else None
            asked = questions.get("result") if questions else None
            ages = [info["age"] for info in (starts, questions) if info and ("result" in info)]
            found[name] = {"starts": len(listed) if isinstance(listed, list) else None,
                           "running": sum(1 for entry in listed if entry.get("state") == "running")
                           if isinstance(listed, list) else None,
                           "questions": len(asked) if isinstance(asked, list) else None,
                           "age": round(max(ages), 3) if ages else None}
        return found

    def keep_list(self, params, body):
        """sandbox-ai keep NAME --json: what the running start got during its run that its project file lacks, each
        item ticked or not (the Stop question's list; "setting": the host's keep_at_stop)."""
        return self.json_of(params["host"], ["keep", start_name(params["name"]), "--json"], 90, ok=(0,))

    def again_list(self, params, body):
        """sandbox-ai keep NAME --last-run --json: what the stopped session's last run released for the run, which its
        Resume offers again (each item offered or not, with why; "setting": the host's again_at_resume)."""
        return self.json_of(params["host"], ["keep", start_name(params["name"]), "--last-run", "--json"], 60,
                            ok=(0,))

    def kept_list(self, params, body):
        """sandbox-ai keep NAME --kept-always --json: what was kept 'always' for the project of the session (the project
        file's allowances, approved always) and whether its next start has it - each item applied, or offered (a start
        that reads no project file lacks what the file kept: resume --take-kept adds it)."""
        return self.json_of(params["host"], ["keep", start_name(params["name"]), "--kept-always", "--json"], 60,
                            ok=(0,))

    def restart_answers(self, params, body):
        """Which questions of a restart the host's sandbox-ai takes the answers of (answers_taken): the page asks only
        those."""
        return answers_taken(params["host"], self.runner)

    def artex_console_of(self, host, name):
        """(console or None, what the host said): `sandbox-ai artex console NAME --json` on HOST. Its answer holds the
        password: never in a refusal or a log line. An older sandbox-ai's list (a name several starts have): the
        start's own entry, by its run first."""
        status, out, err = self.run(host, ["artex", "console", name, "--json"], 60)
        said = printable((err or "").strip())[-600:] or None
        if status != 0:
            if status == 255 or status == 124:
                raise self.failed(host, ["artex"], status, "", err)
            return None, said or f"sandbox-ai artex console: exit status {status}"
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            found = None
        if isinstance(found, list):
            entries = [entry for entry in found if isinstance(entry, dict)]
            chosen = [entry for entry in entries if entry.get("run") == name] or \
                [entry for entry in entries if entry.get("name") == name]
            if len(chosen) > 1:
                return None, (f"several starts are named {name}; name one by its run: "
                              + ", ".join(printable(str(entry.get("run")))[:64] for entry in chosen))
            found = chosen[0] if chosen else None
        if isinstance(found, dict) and found.get("state") == "ended":
            # (an older sandbox-ai on the host answered exit status 0 for an ARTEX that ended: never its dead address)
            log = found.get("log")
            return None, printable(f"error: {name}: ARTEX ended (exit {found.get('exit')})"
                                   + (f"; its output: {log}" if isinstance(log, str) and log else "")
                                   + "; restart the session for a new ARTEX")[:600]
        if not isinstance(found, dict) or not isinstance(found.get("url"), str) \
                or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", found["url"]) \
                or not isinstance(found.get("password"), str) or not found["password"]:
            return None, "sandbox-ai artex console gave no console of this start"
        return found, said

    def artex_console(self, params, body):
        """{"console": {run, name, url, user, data, volume} or null, "said"}: ARTEX's console of the running start
        (--artex) on its host's 127.0.0.1 - never its password (POST .../artex/password: shown only on request). With
        no console, "said" is the host's own words (starting, not forwarded and why, none running)."""
        name = start_name(params["name"])
        found, said = self.artex_console_of(params["host"], name)
        if found is None:
            return {"console": None, "said": said}
        return {"console": {key: printable(str(found[key]))[:200] if found.get(key) is not None else None
                            for key in ("run", "name", "url", "user", "data", "volume")}, "said": None}

    def artex_password(self, params, body):
        """{"password"}: the admin password of ARTEX's console of the running start, asked for on its own (the page's
        Show password). Refused (404) when it has none now."""
        name = start_name(params["name"])
        found, said = self.artex_console_of(params["host"], name)
        if found is None:
            raise Refused(404, said or "no ARTEX console for this start", code="no-console", params={"name": name})
        return {"password": found["password"]}

    def artex_open(self, params, body):
        """{"port"}: ARTEX's console of the running start, opened through this service - https://THIS-NAME:PORT/ is
        that console, let through only with a live session of this web interface (artex_web_proxy); another host's
        through an SSH forward the service holds. Refused when it has no console now."""
        name = start_name(params["name"])
        found, said = self.artex_console_of(params["host"], name)
        if found is None:
            raise Refused(404, said or "no ARTEX console for this start", code="no-console", params={"name": name})
        if self.artex_proxies is None:
            raise Refused(503, "the console is opened through a running service only (sandbox-ai web serve)",
                          code="console-service-only")
        try:
            port = self.artex_proxies.open(host_name(params["host"]), name, int(found["url"].rsplit(":", 1)[1]))
        except (OSError, ValueError) as exc:
            raise Refused(502, f"ARTEX's console of {name} could not be opened here: {printable(exc)[:300]}",
                          code="console-failed", params={"name": name, "error": printable(exc)[:300]}) from None
        return {"port": port}

    def start_action(self, params, body):
        """pause, resume, stop or delete a start; stop (it ends what runs, and a HOME that is not kept with it) and
        delete (its kept HOME goes) need {"confirm": true}: the page asks first, naming the host and the start."""
        name, action = start_name(params["name"]), params["action"]
        if action == "delete":
            stop = flag(body, "stop")
            confirmed(body, "start-delete")
            # {"artex_data": "delete"}: ARTEX's data of it (its findings) goes too - the page's own button for it;
            # else the host keeps it (sandbox-ai artex data lists it). Nothing else is passed on.
            artex = ["--artex-data", "delete"] if body.get("artex_data") == "delete" else []
            args = ["delete", name, "--yes", *artex]

            def running(status, out, err):  # (sessions.delete: "Stop session NAME before deleting it")
                if DAMAGED_DELETE_SAID.search(f"{err}\n{out}"):
                    return DamagedStart(name)
                if not RUNNING_DELETE_SAID.search(f"{err}\n{out}"):
                    return None
                return Refused(409, f"{name} runs", code="start-running",
                               params={"host": host_name(params["host"]), "name": name})
            try:
                return self.done(params["host"], args, refusal=running)
            except DamagedStart:
                # (its session.json cannot be read: deleted as the app deletes it, the page's question named it - a
                # plain delete refuses one; final review 0.2.91)
                return self.done(params["host"], ["delete", name, "--damaged", "--yes"], timeout=240)
            except Refused as exc:
                # {"stop": true}: one that runs or is paused is stopped first, then deleted - the page asked one
                # question for both (its Delete… of a running session; dead-end round R28, as the app's since R26);
                # an orphaned one delete --yes ends itself. Without it: start-running, asked in the row.
                if not stop or exc.code != "start-running":
                    raise
            self.done(params["host"], ["stop", name], timeout=240)
            return self.done(params["host"], args, timeout=240)
        if action == "stop":
            confirmed(body, "start-stop")
            # {"keep": [ids]}: the page asked with the list (GET .../keep): the ticked items are saved into the
            # project file first (refused: nothing stopped), and the stop saves nothing more (--no-keep); without
            # "keep" the host's keep_at_stop decides (an older host: as before).
            decided = []
            if body.get("keep") is not None:
                ids = keep_ids(body["keep"])
                if ids:
                    confirmed(body, "net-keep")
                    self.done(params["host"], ["keep", name, "--yes", *(f"--only={i}" for i in ids)], 90)
                decided = ["--no-keep"]
            if body.get("wait") is not None:  # stop --wait SECONDS: how long to wait for it to end
                wait = whole(body["wait"], "wait", 1, 600)
                return self.done(params["host"], ["stop", name, f"--wait={wait}", *decided], timeout=wait + 60)
            if decided:
                return self.done(params["host"], ["stop", name, *decided], timeout=180)
        if action == "resume":
            options = self.resume_options(body, name)
            self.secrets_there(params["host"], name, options)
            if options:
                try:
                    return self.done(params["host"], ["resume", *options, name], timeout=300)
                except Refused as exc:
                    # A server its catalog has no signed image of (the launcher names `mcp add NAME --build`): the
                    # page offers to build it there (asked), then resumes again.
                    servers = mcp_build_hints(str(exc))
                    if servers:
                        raise Refused(exc.status, str(exc), code="mcp-unpublished-start",
                                      params={"host": params["host"], "names": ", ".join(x["name"] for x in servers),
                                              **{f"server{i}": json.dumps(x) for i, x in enumerate(servers)}}) \
                            from None
                    raise
        return self.done(params["host"], [action, name], timeout=180)

    def secrets_there(self, host, name, options):
        """Before a resume of NAME on another HOST: the secrets its saved options and OPTIONS name (credrefs.start_secrets,
        names only) that HOST keeps none of are refused with secrets-missing - which, and which this machine keeps (the
        page offers to send those: secrets send) - instead of the launcher's "no secret ..." after a start there
        (review 2026-12-21 R1-9; the app asks the same, secret_copy). This machine too: one it keeps none of is asked
        for in the page (a value field, then secrets set). What cannot be read holds nothing up."""
        hosts = module("hosts")

        def via(_name, args, timeout=60, input=None):
            try:
                return self.run(host, args, timeout)
            except Refused as exc:
                return 1, "", str(exc)
        try:
            saved = self.json_of(host, ["session", "options", name, "--json"], 60, ok=(0,))
            words = [word for word in (saved.get("options") or []) if isinstance(word, str)] \
                if isinstance(saved, dict) else []
            missing = hosts.missing_secrets(host_name(host), [*words, *options], via=via)
        except Exception as exc:  # noqa: BLE001 - not read: the launcher there has the last word
            LOG.debug("webui", f"{host}: the secrets of the resume of {name} were not looked at: {printable(exc)}")
            return
        if missing:
            raise Refused(409, "; ".join(f"{host} keeps no secret {secret} ({what})" for secret, what, _ in missing)
                          + ": nothing was resumed", code="secrets-missing",
                          params={"host": host, "names": ", ".join(secret for secret, _, _ in missing),
                                  "here": ",".join(secret for secret, _, kept in missing if kept)})

    @staticmethod
    def resume_options(body, name):
        """resume --restart, --workspace DIR, --mount SOURCE:DESTINATION[:ro|rw], --mcp NAME (each kept for its later
        starts): a restart ends what runs now (start-restart), a directory or a writable mount lets the agent change
        it (workspace-writable), an MCP server is reached by it (mcp-attach); all asked first."""
        options, widens = [], []
        for value in strings(body.get("workspaces", []), "workspaces", 16):
            options.append(f"--workspace={path_or_remote(value, 'a workspace')}")
            widens.append(value)
        mounts = body.get("mounts", [])
        if not isinstance(mounts, list) or len(mounts) > 16:
            raise Refused(400, "mounts is a list of {source, destination, mode}")
        for mount in mounts:
            if not isinstance(mount, dict) or set(mount) - {"source", "destination", "mode"}:
                raise Refused(400, "a mount is {source, destination, mode: ro or rw}")
            source = path_or_remote(mount.get("source"), "a mount's source")
            destination = clean_path(mount.get("destination"), "a mount's destination")
            mode = mount.get("mode") or "ro"
            if mode not in ("ro", "rw") or ":" in (source if not remote_source(source, "") else "") + destination:
                raise Refused(400, "a mount is SOURCE:DESTINATION with ro or rw (no ':' in the paths)")
            options.append(f"--mount={source}:{destination}:{mode}")
            if mode == "rw":
                widens.append(f"{source} (writable)")
        servers = strings(body.get("mcp", []), "mcp", 16)
        for server in servers:
            if not MCP_NAME.fullmatch(server):
                raise Refused(400, "an MCP server's name is 1-32 letters, digits, '_' or '-'")
            options.append(f"--mcp={server}")
        if flag(body, "restart"):
            confirmed(body, "start-restart", name)
            options.append("--restart")
            # what the restart starts with besides, as the host named it (a browser's or a service's restart words:
            # resume NAME --restart --browser KIND ..., --workspace DIR, --mcp NAME): only those options, each with
            # one value, checked as the option's own route checks it
            options += restart_with(body.get("restart_with", []), body, name)
        options += again_words(body)
        options += kept_words(body)
        # --memory SIZE: a start the OOM killer or the memory guard ended is continued with more (the Why card's
        # "Resume with more memory"; `limits` changes a running sandbox only) - a raised limit, asked first
        memory = body.get("memory")
        if memory not in (None, ""):
            if not (isinstance(memory, str) and re.fullmatch(r"[1-9][0-9]{0,5}(?:\.[0-9])?[mgt]", memory)):
                raise Refused(400, "memory is a size such as 16g or 12000m")
            confirmed(body, "limits-raise", f"{name}: memory {memory}")
            options.append(f"--memory={memory}")
        if widens:
            confirmed(body, "workspace-writable", ", ".join(widens))
        if servers:
            confirmed(body, "mcp-attach", f"{', '.join(servers)} to {name}")
        return options

    def rename(self, params, body):
        """sandbox-ai rename OLD NEW: another name for a start (its run id stays)."""
        old, new = start_name(params["name"]), new_start_name(body.get("new"))
        return self.done(params["host"], ["rename", old, new], 60)

    def export_bundle(self, params, body):
        """sandbox-ai board export --session NAME -: the session's bundle (one JSON document; the images go along only
        from the command line or the app: --images makes an archive), for the page to offer as a download. Never a
        secret's value in it (the command's own rule); this machine's paths and names are."""
        name = start_name(params["name"])
        status, out, err = self.run(params["host"], ["board", "export", f"--session={name}", "-"], 300)
        if status != 0:
            raise self.failed(params["host"], ["board", "export"], status, out, err)
        try:
            bundle = json.loads(out)
        except (ValueError, RecursionError):
            raise Refused(502, "sandbox-ai board export: not a bundle", code="answer-unreadable",
                          params={"command": "sandbox-ai board export", "host": params["host"]}) from None
        if not isinstance(bundle, dict) or bundle.get("schema") != "sandbox-ai-bundle":
            raise Refused(502, "sandbox-ai board export: not a bundle", code="answer-unreadable",
                          params={"command": "sandbox-ai board export", "host": params["host"]})
        file = re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-.") or "session"
        return {"file": f"{file}.sandbox-ai-bundle.json", "bundle": bundle}

    def import_bundle(self, params, body):
        """sandbox-ai board import - --json (--check | --yes): BODY {"bundle": the bundle's document, "map": {marker or
        path: folder there}, "values": {name: value}, "as": board name, "replace": ["KIND:NAME"], "check": true} -
        the plan (check, nothing written), or, confirmed (board-import), its parts written and the board kept (never
        started)."""
        # "path" in place of "bundle": a bundle file on that host - an archive with images, or one too large for a
        # request (board import PATH there; it was "import it with sandbox-ai board import": dead-end round 2, W17)
        bundle, where = body.get("bundle"), body.get("path")
        # "upload" in place of "bundle": a bundle file of this machine too large for a request (PUT /api/uploads
        # first), sent on the command's standard input as the document would be - it was bundle-too-large, "give its
        # path on that host instead" (weekly review R2-A, B3; r5 U6)
        sent = None
        if body.get("upload") not in (None, ""):
            source = uploaded(body["upload"])
            with open(source, "rb") as file:
                sent = file.read(BUNDLE_UPLOAD_LIMIT + 1)
            try:
                bundle = json.loads(sent) if len(sent) <= BUNDLE_UPLOAD_LIMIT else None
            except (ValueError, RecursionError):
                bundle = None
            if not isinstance(bundle, dict) or bundle.get("schema") != "sandbox-ai-bundle":
                raise Refused(400, "the uploaded file is no bundle of a sandbox-ai board export (an archive with images "
                                   "is taken from its path on that host)")
            sent = sent.decode("utf-8", "replace")
        if where not in (None, ""):
            where = clean_path(where, "the bundle")
        elif not isinstance(bundle, dict) or bundle.get("schema") != "sandbox-ai-bundle":
            raise Refused(400, "bundle is the document of a sandbox-ai board export (or path: its file on that host)")
        check = body.get("check", True)
        if not isinstance(check, bool):
            raise Refused(400, "check is true or false")
        args = ["board", "import", where or "-", "--json", "--check" if check else "--yes"]
        maps, values = body.get("map") or {}, body.get("values") or {}
        if not isinstance(maps, dict) or not isinstance(values, dict) or len(maps) > 200 or len(values) > 200:
            raise Refused(400, "map and values are objects")
        for old, new in maps.items():
            old, new = one_line(old, "a folder of the bundle", 4096), one_line(new, "a folder there", 4096)
            if not new.startswith(("/", "~/")):
                raise Refused(400, f"{printable(new)[:200]}: give the folder as an absolute path")
            args.append(f"--map={old}={new}")
        for name, value in values.items():
            if not (isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", name)):
                raise Refused(400, "a value's name is its placeholder's (lower-case letters, digits and -)")
            args.append(f"--value={name}={one_line(value, 'a value', 4096)}")
        if body.get("as") not in (None, ""):
            if not (isinstance(body["as"], str) and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", body["as"])):
                raise Refused(400, "as is a board's name: lower-case letters, digits, _ and -", code="bad-name",
                              params={"what": "board"})
            args.append(f"--as={body['as']}")
        for item in strings(body.get("replace", []), "replace", 50):
            if not re.fullmatch(r"(?:mcp|llm|kit|variant|preset|image|board):[A-Za-z0-9][A-Za-z0-9_.@-]{0,63}", item):
                raise Refused(400, "replace takes KIND:NAME (mcp, llm, kit, variant, preset, image, board)")
            args.append(f"--replace={item}")
        if body.get("unsigned") is True:  # an MCP server of a catalog not signed (as mcp import --unsigned)
            args.append("--unsigned")
        if not check:
            confirmed(body, "board-import")
        text = None if where else sent if sent is not None else json.dumps(bundle)
        if text is not None and sent is None and len(text) > BODY_LIMIT:
            raise Refused(413, "the bundle is too large for a request: give its path on that host instead",
                          code="bundle-too-large")
        found = self.json_of(params["host"], args, 300, input=text)
        if not isinstance(found, dict) or not isinstance(found.get("problems"), list):
            raise Refused(502, "sandbox-ai board import: not a plan", code="answer-unreadable",
                          params={"command": "sandbox-ai board import", "host": params["host"]})
        return found

    def checkpoints(self, params, body):
        """sandbox-ai checkpoint list NAME --json: the checkpoints of a start's workspaces, newest first ([] when it
        has none yet)."""
        args = ["checkpoint", "list", start_name(params["name"]), "--json"]
        status, out, err = self.run(params["host"], args, 60)
        if status != 0 and "has checkpoints" in (err or ""):
            return []  # (no start of that name has any to go by: as the app says it)
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(params["host"], args, status, out, err) from None
        return found if isinstance(found, list) else []

    def take_checkpoint(self, params, body):
        """sandbox-ai checkpoint create NAME --json [--label TEXT]: a checkpoint of its workspaces now (adds, removes
        nothing)."""
        args = ["checkpoint", "create", start_name(params["name"]), "--json"]
        if body.get("label") not in (None, ""):
            args.append(f"--label={one_line(body['label'], 'label', 500)}")
        return self.json_of(params["host"], args, 1800, ok=(0,))

    def checkpoint_diff(self, params, body):
        """sandbox-ai checkpoint diff ID --json: what changed in its folders since (at most 2000 paths per kind)."""
        return self.json_of(params["host"], ["checkpoint", "diff", checkpoint_id(params["id"]), "--json"], 600,
                            ok=(0,))

    def checkpoint_preview(self, params, body):
        """sandbox-ai checkpoint restore ID --dry-run --json: what a restore would change (nothing is written)."""
        return self.json_of(params["host"], ["checkpoint", "restore", checkpoint_id(params["id"]), "--dry-run",
                                             "--json"], 600, ok=(0,))

    def checkpoint_restore(self, params, body):
        """sandbox-ai checkpoint restore ID --yes --json [--path P]...: confirmed (checkpoint-restore), the folders
        (or the paths P) put back; a checkpoint of the state before is taken first (its id: "before")."""
        ident = checkpoint_id(params["id"])
        paths = [one_line(path, "a path", 4096) for path in strings(body.get("paths", []), "paths", 50)]
        confirmed(body, "checkpoint-restore", f"restore {ident}")
        return self.json_of(params["host"], ["checkpoint", "restore", ident, "--yes", "--json",
                                             *(f"--path={path}" for path in paths)], 1800, ok=(0,))

    def checkpoint_delete(self, params, body):
        """sandbox-ai checkpoint delete ID --yes: confirmed (checkpoint-delete), it and the content only it held go."""
        ident = checkpoint_id(params["id"])
        confirmed(body, "checkpoint-delete", f"delete {ident}")
        return self.done(params["host"], ["checkpoint", "delete", ident, "--yes"], 300)

    def history(self, params, body):
        """sandbox-ai list --history NAME --json: what happened to NAME (start, exit, pause, resume, rename)."""
        found = self.json_of(params["host"], ["list", "--history", start_name(params["name"]), "--json"], 30)
        if not isinstance(found, list):
            raise Refused(502, "sandbox-ai list --history: not a list", code="answer-unreadable",
                          params={"command": "sandbox-ai list --history", "host": params["host"]})
        return [entry for entry in found if isinstance(entry, dict)]

    def why(self, params, body):
        """sandbox-ai why NAME: {"output", "fix"?} - when and by what it ended, its last lines, what to do; a fix it
        names (the system journal not readable: sudo usermod ...) is kept here and offered as a button (fix-root
        terminal of that host, where sudo asks), its lines taken out of the text."""
        args = ["why", start_name(params["name"])]
        status, out, err = self.run(params["host"], args, 60)
        if status != 0:
            raise self.failed(params["host"], args, status, out, err)
        fix = said_fix(out)
        if fix is None:
            return {"output": out}
        ident, commands = fix
        remember_said(params["host"], ident, commands)
        found = FIX_BLOCK.search(out)
        return {"output": (out[:found.start()] + out[found.end():]).rstrip() + "\n",
                "fix": {"id": ident, "steps": plan_fix_steps({"commands": commands}),
                        "commands": " && ".join(shlex.join(command) for command in commands)}}

    def start_log(self, params, body):
        """A start's own log, read only: {"log", "path", "size", "end", "skipped_bytes", "restarted", "limit", "lines"}
        of sandbox-ai logs NAME --LOG --json --lines N [--since END] on its host (bounded there, secrets masked), or
        {"output"} of the summary (sandbox-ai logs NAME) and the approvals history (approvals history NAME); every
        line printable."""
        name, which = start_name(params["name"]), params["log"]
        if which in ("summary", "approvals"):
            args = ["logs", name] if which == "summary" else ["approvals", "history", name]
            status, out, err = self.run(params["host"], args, 180)
            if status != 0:
                raise self.failed(params["host"], args, status, out, err)
            return {"output": printable_lines(out.strip()[-200_000:])}
        args = ["logs", *([] if which == "launcher" else [name]), f"--{which}", "--json", "--lines",
                str(START_LOG_LINES), *(["--since", params["since"]] if params.get("since") is not None else [])]
        found = self.json_of(params["host"], args, 60, ok=(0,))
        if not isinstance(found, dict) or not isinstance(found.get("lines"), list):
            raise Refused(502, "sandbox-ai logs: not a log", code="answer-unreadable",
                          params={"command": "sandbox-ai logs", "host": params["host"]})
        keep = ("log", "path", "size", "start", "end", "skipped_bytes", "restarted", "limit")
        shown = {key: found.get(key) for key in keep if isinstance(found.get(key), (int, str, bool))}
        shown["path"] = printable(str(found.get("path") or ""))
        shown["lines"] = [printable(line) for line in found["lines"][-START_LOG_LINES:] if isinstance(line, str)]
        return shown

    def session_memory(self, params, body):
        """sandbox-ai session memory NAME --from SOURCE --json [--file F]: the agent's memory of a start - its files,
        or one file with its text (F: a name of that list)."""
        args = ["session", "memory", start_name(params["name"]), f"--from={params['source']}", "--json"]
        if params.get("file") is not None:
            args.append(f"--file={listed_file(params['file'])}")
        return self.json_of(params["host"], args, 120, ok=(0,))

    def session_files(self, params, body):
        """sandbox-ai session files NAME --json [--file F [--full]]: the agents' session files of a start, or one as a
        conversation."""
        args = ["session", "files", start_name(params["name"]), "--json"]
        if params.get("file") is not None:
            args.append(f"--file={listed_file(params['file'])}")
            if params.get("full"):
                args.append("--full")
        return self.json_of(params["host"], args, 300, ok=(0,))

    def session_files_search(self, params, body):
        """sandbox-ai session files NAME --json --search PATTERN [--text TEXT] [--case] on the start's host: the session
        files whose name (with a /: path) matches PATTERN - *, ?, [abc], ** for any folders, a part of the name without
        a wildcard - and with TEXT those that hold it, each with its line; bounded there, a login or key never looked
        into (session_inspect.search). Read only."""
        pattern, text, case = body.get("pattern"), body.get("text"), body.get("case", False)
        pattern = "" if pattern is None else pattern  # (null says nothing: every name)
        for what, value in (("pattern", pattern), ("text", text)):
            if value is not None and (not isinstance(value, str) or len(value) > 500 or not value.isprintable()):
                raise Refused(400, f"{what}: one line of printable text, at most 500 characters")
        if not isinstance(case, bool):
            raise Refused(400, "case is true or false")
        args = ["session", "files", start_name(params["name"]), "--json", f"--search={pattern.strip()}",
                *([f"--text={text}"] if text else []), *(["--case"] if case else [])]
        found = self.json_of(params["host"], args, 300, ok=(0,))
        if not isinstance(found, dict) or not isinstance(found.get("search"), dict):
            raise Refused(502, "not what sandbox-ai session files --search says", code="answer-unreadable",
                          params={"command": "sandbox-ai session files --search", "host": params["host"]})
        return found

    def session_secret_file(self, params, body):
        """sandbox-ai session files NAME --json --file F [--full] --show-secret: confirmed (show-secret-file), the text
        of a session file marked as a login or key."""
        name, file = start_name(params["name"]), listed_file(params["file"])
        confirmed(body, "show-secret-file", f"show {file} of {name}")
        if not isinstance(body.get("full", False), bool):
            raise Refused(400, "full is true or false")
        return self.json_of(params["host"], ["session", "files", name, "--json", f"--file={file}",
                                             *(["--full"] if body.get("full") else []), "--show-secret"], 300, ok=(0,))

    def memory_secret_file(self, params, body):
        """sandbox-ai session memory NAME --from SOURCE --json --file F --show-secret: confirmed (show-secret-file),
        the text of a memory file marked as a login or key."""
        name, file = start_name(params["name"]), listed_file(params["file"])
        confirmed(body, "show-secret-file", f"show {file} of {name}")
        return self.json_of(params["host"], ["session", "memory", name, f"--from={params['source']}", "--json",
                                             f"--file={file}", "--show-secret"], 120, ok=(0,))

    def rules_check(self, params, body):
        """sandbox-ai rules check --json [--project=DIR]: the rulesets of that host's user, its policy and the
        project file of DIR, each with its problems ({"rulesets", "ok"}; nothing is changed)."""
        project = body.get("project")
        args = ["rules", "check", "--json", *([] if project in (None, "") else
                                              [f"--project={clean_path(project, 'project')}"])]
        found = self.json_of(params["host"], args, 60, ok=(0, 1))
        if not isinstance(found, dict) or not isinstance(found.get("rulesets"), list):
            raise Refused(502, "sandbox-ai rules check: not a result", code="answer-unreadable",
                          params={"command": "sandbox-ai rules check", "host": params["host"]})
        return found

    def session_export(self, params, body):
        """sandbox-ai session export NAME PATH --json [--include-secrets --yes]: confirmed (session-export; with
        include_secrets: session-export-secrets, its logins and keys taken in), the start's folder as a new tar.gz at
        PATH on its host; what was left out is in the answer."""
        name = start_name(params["name"])
        path = clean_path(body.get("path"), "the archive")
        include, files = flag(body, "include_secrets"), flag(body, "with_workspace")
        confirmed(body, "session-export-secrets" if include else "session-export",
                  f"export {name} to {path}" + (" with its logins and keys" if include else ""))
        return self.json_of(params["host"], ["session", "export", name, "--json",
                                             *(["--include-secrets", "--yes"] if include else []),
                                             *(["--with-workspace"] if files else []), "--", path], 3600,
                            ok=(0,))

    def session_duplicate(self, params, body):
        """sandbox-ai session duplicate NAME NEW --json [--with-workspace] [--include-secrets] [--grant-approvals]
        [--yes]: a second session of that host from the state of NAME (not started). Its logins and keys along are
        confirmed (session-export-secrets), its network approvals granted again too (session-grant-approvals)."""
        name = start_name(params["name"])
        new = body.get("new")
        if not (isinstance(new, str) and SESSION_NAME.fullmatch(new)):
            raise Refused(400, "the new session's name is 1-40 letters, digits, '_', '.' or '-'", code="bad-name",
                          params={"what": "session"})
        include, grant, files = flag(body, "include_secrets"), flag(body, "grant_approvals"), flag(body, "with_workspace")
        folder = body.get("folder")  # where it works: the copy goes there, or it works in that folder as it is
        if folder is not None and folder != "":
            folder = clean_path(folder, "the folder")
        if include:
            confirmed(body, "session-export-secrets", f"duplicate {name} as {new} with its logins and keys")
        if grant:
            confirmed(body, "session-grant-approvals", f"duplicate {name} as {new} with its network approvals")
        return self.json_of(params["host"], ["session", "duplicate", name, new, "--json",
                                             *(["--with-workspace"] if files else []),
                                             *(["--folder", folder] if folder else []),
                                             *(["--include-secrets"] if include else []),
                                             *(["--grant-approvals"] if grant else []),
                                             *(["--yes"] if include or grant else [])], 7200, ok=(0,))

    def session_new_from(self, params, body):
        """sandbox-ai session new-from NAME --json [--name NEW] [--workspace DIR ...] [--start] on that host: the plan of
        a new sandbox with the settings of NAME (its agent, options, MCP servers, kits ...; its own HOME and
        conversation) - {"from", "agent", "name", "line", "workspaces", "dropped", "problems", "started"} - and with
        "start" that sandbox started there. BODY "workspaces": folders there in place of NAME's (absent: NAME's). A plan
        with problems is the answer (the command exits 1 with it); a session a canary paused is its canary question
        (canary-paused: a start from its settings is the human's answer alone)."""
        name = start_name(params["name"])
        new = body.get("as")
        if new not in (None, "") and not (isinstance(new, str) and SESSION_NAME.fullmatch(new)):
            raise Refused(400, "the new session's name is 1-40 letters, digits, '_', '.' or '-'", code="bad-name",
                          params={"what": "session"})
        folders = body.get("workspaces")
        if folders is None:
            folders = []
        if not isinstance(folders, list) or len(folders) > 16:
            raise Refused(400, "workspaces is a list of folders on that host (16 at most)")
        folders = [clean_path(folder, "a workspace") for folder in folders]
        start = flag(body, "start")
        return self.json_of(params["host"], ["session", "new-from", name, "--json", *(["--name", new] if new else []),
                                             *[word for folder in folders for word in ("--workspace", folder)],
                                             *(["--start"] if start else [])], NEW_FROM_SECONDS if start else 150)

    def session_preset(self, params, body):
        """sandbox-ai session preset NAME --as ID [--title TEXT] [--without-workspaces] [--replace] --json on that
        host: a preset of yours there from the settings of NAME (its folders as values; logins and credentials left out
        and said) - {"id", "path", "values", "left_out", ...}. An id taken there is preset-there (the page offers
        Replace: BODY "replace")."""
        name, ident, title = start_name(params["name"]), body.get("id"), body.get("title")
        if not (isinstance(ident, str) and PRESET_ID.fullmatch(ident)):
            raise Refused(400, "the preset's id is 1-64 lower-case letters, digits and '-'", code="bad-name",
                          params={"what": "preset"})
        if title not in (None, "") and not (isinstance(title, str) and len(title) <= 200 and title.isprintable()):
            raise Refused(400, "the preset's title is one line of text (200 characters at most)")
        host = params["host"]

        def there(status, out, err):  # (an id taken there: Replace it, right in the page - never --replace to type;
            # weekly review 2026-12-27 R4, B11)
            if PRESET_THERE.search(f"{err}\n{out}"):
                return Refused(409, f"{ident} is a preset of yours on {host} already", code="preset-there",
                               params={"id": ident, "host": host})
            return None
        return self.json_of(host, ["session", "preset", name, "--as", ident,
                                   *(["--title", title] if title else []),
                                   *(["--without-workspaces"] if flag(body, "without_workspaces") else []),
                                   *(["--replace"] if flag(body, "replace") else []),
                                   "--json"], 150, ok=(0,), refusal=there)

    def saved_options(self, params, body):
        """sandbox-ai session options NAME --json on that host: {"session", "state", "options": [its saved options in
        their long forms]} - what its next start takes (its project file's are not among them)."""
        return self.json_of(params["host"], ["session", "options", start_name(params["name"]), "--json"], 60, ok=(0,))

    def saved_options_drop(self, params, body):
        """sandbox-ai session options NAME --drop-option=SPEC... --json on that host: each SPEC (OPTION or
        OPTION=VALUE, without its dashes) taken out of the saved options, kept for the later starts; the session is not
        started (a running one runs on with what it has). Less for it to reach or use: asked nothing."""
        name, drops = start_name(params["name"]), body.get("drop")
        if not isinstance(drops, list) or not 0 < len(drops) <= 32 or not all(
                isinstance(spec, str) and 0 < len(spec) <= 640 and spec.isprintable() and not spec.startswith("-")
                for spec in drops):
            raise Refused(400, "drop is a list of saved options, each OPTION or OPTION=VALUE without its dashes "
                               "(32 at most)")
        return self.json_of(params["host"], ["session", "options", name, *(f"--drop-option={spec}" for spec in drops),
                                             "--json"], 60, ok=(0,))

    @staticmethod
    def transfer_words(params, body):
        """The words `[HOST:]NAME TARGET [--as NEW] [--map=A=B]... [--with-workspace]` of a session's copy or move as
        the page asks for it: the session NAME of the route's host to BODY "to" - another host of sandbox-ai hosts,
        or this machine (local) for a host's session; "map": [[folder of its host, folder there]]."""
        name, source, target = start_name(params["name"]), host_name(params["host"]), body.get("to")
        local = module("hosts").LOCAL
        if not isinstance(target, str) or host_name(target) == source or target not in [local, *hosts_file()]:
            raise Refused(400, "to is another host of sandbox-ai hosts (or local for a session of a host)",
                          code="no-host", params={"host": target if isinstance(target, str) else ""})
        new = body.get("as")
        if new not in (None, "") and not (isinstance(new, str) and SESSION_NAME.fullmatch(new)):
            raise Refused(400, "the session's name there is 1-40 letters, digits, '_', '.' or '-'", code="bad-name",
                          params={"what": "session"})
        maps = body.get("map") or []
        if not isinstance(maps, list) or len(maps) > 64:
            raise Refused(400, "map is a list of [folder of its host, folder there] (64 at most)")
        words = [name if source == local else f"{source}:{name}", target, *(["--as", new] if new else [])]
        for pair in maps:
            if not (isinstance(pair, list) and len(pair) == 2):
                raise Refused(400, "map is a list of [folder of its host, folder there]")
            here, there = clean_path(pair[0], "a folder of its host"), clean_path(pair[1], "its folder there")
            if "=" in here:
                raise Refused(400, "a folder with '=' in it cannot be mapped")
            words.append(f"--map={here}={there}")
        return words + (["--with-workspace"] if flag(body, "with_workspace") else [])

    def session_transfer_plan(self, params, body):
        """sandbox-ai session copy [HOST:]NAME TARGET ... --plan-folders, on this machine: where each folder of the
        session goes on the target, as that host answers ({"folders": [{"path", "there", "action", "sure", "why"}]});
        nothing is asked, made or sent. With "replace" the plan is the one of a copy that replaces a session of that
        name there: the target answers with the place an earlier run of the same copy made ("again"), not a second
        folder beside it."""
        words = self.transfer_words(params, body)
        local = module("hosts").LOCAL
        args = ["session", "copy", *words, *(["--replace"] if flag(body, "replace") else []), "--plan-folders"]
        status, out, err = self.run(local, args, 180)
        if status != 0:  # (a host that did not answer: its key, its trust, the install or a retry, right there)
            raise self.transfer_unreached(host_name(params["host"]), words[1], f"{err}\n{out}") \
                or self.failed(local, args, status, out, err)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(local, args, status, out, err) from None

    def session_transfer_folders(self, params, body):
        """The folders at BODY "path" on the target BODY "to" (no path: that user's HOME), for the card's Choose…:
        asked of the target itself (`sandbox-ai session import - --place --json` with {"list"}: names only, nothing is
        made) - {"path" (the nearest folder that exists), "parent", "folders": [names], "more", "problem"}."""
        target, path = self.transfer_words(params, {"to": body.get("to")})[1], body.get("path")
        request = {"folders": [], "list": clean_path(path, "a folder on the target") if path not in (None, "") else ""}
        answer = self.json_of(target, ["session", "import", "-", "--place", "--json"], 90, ok=(0,),
                              input=json.dumps(request))
        listing = module("transfer_folders").listing_of(answer)
        if listing is None:
            raise too_old(target, None, "listing the folders of a place there")
        return listing

    def session_transfer(self, params, body):
        """sandbox-ai session copy|move [HOST:]NAME TARGET [--as NEW] [--map=A=B]... [--with-workspace] [--replace]
        [--delete-source] --fix, on this machine (it relays between the hosts): confirmed (session-transfer). The
        places the page showed go as --map; what the target lacks for its start is made there (--fix); with
        delete_source a move deletes the session at its host once it runs at the target."""
        words = self.transfer_words(params, body)
        move, replace, delete = flag(body, "move"), flag(body, "replace"), flag(body, "delete_source")
        if delete and not move:
            raise Refused(400, "delete_source belongs to a move")
        if flag(body, "finish"):
            # (what an earlier one imported there and did not start: started there, a move then stops it at its host
            # - nothing is sent again: transfer_finish, copy review 2026-12-29 C6)
            confirmed(body, "session-transfer", f"start {words[0]} on {words[1]}"
                      + (", then stop it at its host" if move else "") + (", deleting it there" if delete else ""))
            return self.done(module("hosts").LOCAL, ["session", "move" if move else "copy",
                                                     *[word for word in words if word != "--with-workspace"],
                                                     "--finish", *(["--delete-source"] if delete else [])], 3600,
                             refusal=lambda status, out, err: self.transfer_lacks(
                                 host_name(params["host"]), words[1], f"{err}\n{out}"))
        confirmed(body, "session-transfer", f"{'move' if move else 'copy'} {words[0]} to {words[1]}"
                  + (", replacing a session of that name there" if replace else "")
                  + (", deleting it at its host afterwards" if delete else ""))
        return self.done(module("hosts").LOCAL, ["session", "move" if move else "copy", *words,
                                                 *(["--replace"] if replace else []),
                                                 *(["--delete-source"] if delete else []), "--fix"], 7200,
                         refusal=lambda status, out, err: self.transfer_lacks(
                             host_name(params["host"]), words[1], f"{err}\n{out}"))

    LACKS_SECRET = re.compile(r"^sandbox-ai session (?:copy|move): (\S+) keeps no secret ([A-Za-z_][A-Za-z0-9_]{0,63}) "
                              r"\([^\n]*?\); (neither does |[^\n;]{1,80} does: )", re.M)

    LOCKED_ON = re.compile(r"(?:the secrets on ([a-z0-9][a-z0-9_-]{0,31}) are locked|\bon ([a-z0-9][a-z0-9_-]{0,31}): "
                           r"the secrets are locked)[^\n]{0,300}")

    # (transfer_folders.settle_name: "HOST has a session NAME already (STATE): choose another name ...")
    TAKEN_ON = re.compile(r"nothing was (?:copied|moved): ([a-z0-9][a-z0-9_-]{0,31}|this machine) has a session "
                          r"([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) already")

    OLDER_ON = re.compile(r"the sandbox-ai on ([a-z0-9][a-z0-9_-]{0,31}) is older and cannot (?:send|take) a session's state")

    # (sessions.copy_session, session_state.unreachable and its relay: which host was not reached, and how ssh ended)
    UNREACHED = re.compile(r"^sandbox-ai session (?:copy|move): (?:([a-z0-9][a-z0-9_-]{0,31}) (?:was not reached over "
                           r"SSH \(exit status (\d{1,3})\)|(did not answer)[^\n]{0,80})|[^\n]{1,200} could not be "
                           r"exported on ([a-z0-9][a-z0-9_-]{0,31}) \(it was not reached\)):?[^\n]*\n?((?:  [^\n]*\n?)*)",
                           re.M)

    @staticmethod
    def transfer_unreached(source, target, said):
        """The refusal of a copy or move (or its plan) that ended because one of its two hosts was not reached over
        SSH (audit r4, V2): that host as params.host with why - host-key-changed, key-refused, not-installed
        (hosts.ssh_failure reads ssh's own lines, which the command passed on), no answer in time, else
        host-unreachable - so the page offers the key, the trust, the install or a retry and does the same again.
        None: it failed of something else, or names a host the request does not."""
        found = Api.UNREACHED.search(said)
        hosts = module("hosts")
        host = found and (found[1] or found[4])
        if not host or host not in (source, target) or host == hosts.LOCAL:
            return None
        status = 124 if found[3] else int(found[2]) if found[2] else 255
        lines = "\n".join(line.strip() for line in found[5].splitlines() if "sandbox-ai hosts test" not in line)
        problem, text = hosts.ssh_failure(host, status, "", lines)
        code = problem or ("timeout" if status == 124 else "host-unreachable")
        return Refused(502, f"{host}: {text}" if not problem else text, code=code,
                       params={"host": host, "command": "sandbox-ai session", "status": status})

    def transfer_lacks(self, source, target, said):
        """The refusal of a copy or move that stopped before anything was sent because TARGET keeps none of the
        secrets its start names (sessions.say_lacking's lines in SAID): secrets-missing with the names, those its
        keeper has ("here") and that keeper when it is the session's host ("from": sent from there, secrets send
        --from) - the page brings them to TARGET and does it again. A locked store (the target's, looked at before
        anything is sent; the session's host's, whose secret was to be sent): secrets-locked with that host. None: it
        failed of something else."""
        local = module("hosts").LOCAL
        unreached = self.transfer_unreached(source, target, said)
        if unreached:
            return unreached
        old = self.OLDER_ON.search(said)
        if old and old[1] in (source, target) and old[1] != local:
            # (its Update is offered right there, then the same again)
            return too_old(old[1], module("hosts").known_version(old[1])[0], "a session's state sent between hosts")
        taken = self.TAKEN_ON.search(said)
        if taken and (taken[1] == target or taken[1] == "this machine" and target == local):
            # (the page's "Replace it on HOST" ticks its box and does the same again; the name's field takes another)
            return Refused(409, f"{target} has a session {taken[2]} already", code="session-taken",
                           params={"host": target, "name": taken[2]})
        locked = self.LOCKED_ON.search(said)
        if locked and (locked[1] or locked[2]) in (source, target) and (locked[1] or locked[2]) != local:
            # (whose store it is: the page's Unlock… is for that host, then the same again)
            return Refused(409, printable(locked[0])[:300], code="secrets-locked",
                           params={"host": locked[1] or locked[2]})
        found = [(name, not kept.startswith("neither")) for there, name, kept in self.LACKS_SECRET.findall(said)
                 if there == target]
        if not found:
            # (it is there, imported, and its start failed - or the connection ended and whether it was kept is not
            # known: said from that line on, with "Start it there" on the page: transfer_finish, C6/C7)
            landed = re.search(r"^sandbox-ai session (?:copy|move): [^\n]{1,300} was imported on [^\n]{1,300} as "
                               r"([A-Za-z0-9][A-Za-z0-9_.-]{0,39}), but its start there failed[^\n]*$", said, re.M) or \
                re.search(r"^sandbox-ai session (?:copy|move): [^\n]{1,400} whether it kept ([A-Za-z0-9][A-Za-z0-9_.-]"
                          r"{0,39}) cannot be told yet[^\n]*$", said, re.M)
            return Refused(502, printable(said[landed.start():].strip()[:4000]), code="imported-not-started",
                           params={"host": target, "name": landed[1]}) if landed else None
        return Refused(409, "; ".join(f"{target} keeps no secret {name}" for name, _ in found)
                       + ": nothing was sent", code="secrets-missing",
                       params={"host": target, "names": ", ".join(name for name, _ in found),
                               "here": ",".join(name for name, kept in found if kept),
                               "from": "" if source == local else source})

    def session_import(self, params, body):
        """sandbox-ai session import PATH --json [--as NAME] [--map=THERE=HERE]... [--check] [--replace]
        [--no-workspace] [--grant-approvals] [--yes] [--checked=SHA256]: an archive of session export on that host (a
        path there) as a session of it. With check: what it starts with and what it asks (nothing kept); else confirmed
        (session-import: what it asks was shown by its check; session-grant-approvals with grant_approvals), and with
        "checked" (the check's manifest_sha256) only the archive that check looked at (review 0.2.81 c: it is read
        again for the import, and one rewritten since was imported with the --yes of the other's question)."""
        # "upload" in place of "path": an archive this page sent (PUT /api/uploads), read by that host on the
        # command's standard input (session import -: no path there, nothing of it kept there) - W4
        upload = body.get("upload")
        source = uploaded(upload) if upload not in (None, "") else None
        path = "-" if source else clean_path(body.get("path"), "the archive")
        checked = body.get("checked")
        if checked is not None and not (isinstance(checked, str) and re.fullmatch(r"[0-9a-f]{64}", checked)):
            raise Refused(400, "checked is the manifest_sha256 of the archive's check (64 hexadecimal digits)")
        check, replace, grant, no_workspace = (flag(body, key) for key in ("check", "replace", "grant_approvals",
                                                                            "no_workspace"))
        name = body.get("as")
        if name is not None and not (isinstance(name, str) and SESSION_NAME.fullmatch(name)):
            raise Refused(400, "the session's name is 1-40 letters, digits, '_', '.' or '-'", code="bad-name",
                          params={"what": "session"})
        maps = body.get("map") or []
        if not isinstance(maps, list) or len(maps) > 64:
            raise Refused(400, "map is a list of [folder there, folder here] (64 at most)")
        words = []
        for pair in maps:
            if not (isinstance(pair, list) and len(pair) == 2):
                raise Refused(400, "map is a list of [folder there, folder here]")
            there, here = clean_path(pair[0], "a folder there"), clean_path(pair[1], "its folder here")
            if "=" in there:
                raise Refused(400, "a folder with '=' in it cannot be mapped")
            words.append(f"--map={there}={here}")
        shown = "the uploaded archive" if source else path
        if not check:
            confirmed(body, "session-import", f"import {shown}" + (f" as {name}" if name else ""))
            if grant:
                confirmed(body, "session-grant-approvals", f"import {shown} with its network approvals")
        args = ["session", "import", "--json", *(["--as", name] if name else []), *words,
                *(["--check"] if check else []), *(["--replace"] if replace else []),
                *(["--no-workspace"] if no_workspace else []),
                *(["--grant-approvals"] if grant and not check else []), *([] if check else ["--yes"]),
                *([f"--checked={checked}"] if checked and not check else []), "--", path]
        if not source:
            return self.json_of(params["host"], args, 7200, ok=(0,), refusal=lambda status, out, err:
                                self.import_lacks(host_name(params["host"]), f"{err}\n{out}"))
        found = self.file_json(params["host"], args, source, 7200, refusal=lambda status, out, err:
                               self.import_lacks(host_name(params["host"]), f"{err}\n{out}"))
        if not check:
            drop_upload(upload)  # (imported: the archive is not kept here any longer)
        return found

    def file_json(self, host, args, source, timeout=3600, refusal=None):
        """The JSON `sandbox-ai ARGS` printed on HOST with this machine's file SOURCE as its standard input
        (file_runner: hosts.run_with_file); a failure as json_of says one."""
        host = host_name(host)
        older = newer_needed(host, args, self.runner)
        if older:
            raise older
        try:
            status, out, err = self.file_runner(host, list(args), source, timeout=timeout)
        except ValueError as exc:  # no such host, or hosts.json cannot be read
            hosts_file()
            raise Refused(404, printable(exc)[:600], code="no-host", params={"host": host}) from None
        older = too_old_said(host, args, status, err)
        if older:
            raise older
        if status != 0:
            raise (refusal(status, out, err) if refusal else None) or self.failed(host, args, status, out, err)
        try:
            return json.loads(out)
        except (ValueError, RecursionError):
            raise self.failed(host, args, status, out, err) from None

    def upload_limits(self, params, body):
        """{"limit": the most bytes an upload may have, "free": what the service's disk takes now, "kept_seconds"}:
        said by the page before a file is sent."""
        return {"limit": UPLOAD_LIMIT, "free": upload_room(), "kept_seconds": UPLOAD_KEPT}

    def upload_drop(self, params, body):
        return {"dropped": drop_upload(params["id"])}

    def folder_list(self, params, body):
        """sandbox-ai folder list --root DIR --json [NAME]: {"path", "entries": [{"name", "kind", "size"}], "more"} -
        what a folder below a sandbox's folder holds on that host (names only, nothing is read)."""
        root, at = clean_path(body.get("root"), "the folder"), body.get("at")
        return self.json_of(params["host"], ["folder", "list", "--root", root, "--json",
                                             *(["--", folder_name(at)] if at not in (None, "") else [])], 60, ok=(0,))

    def folder_put(self, params, body):
        """sandbox-ai folder put --root DIR [--replace] --json -- NAME with the uploaded file (BODY "upload": PUT
        /api/uploads) on its standard input: a file of this browser in a sandbox's folder on that host. Over a file
        that is there: asked first (file-replace). The upload is removed here once it is there."""
        root, name = clean_path(body.get("root"), "the folder"), folder_name(body.get("name"))
        replace = flag(body, "replace")
        if replace:
            confirmed(body, "file-replace", f"{name} in {root}")
        source = uploaded(body.get("upload"))
        host = host_name(params["host"])

        def refusal(status, out, err):  # (folders.put: "NAME is there already: nothing was written")
            return Refused(409, f"{name} is in {root} already", code="file-there",
                           params={"host": host, "name": name, "root": root}) \
                if "is there already" in str(err) else None
        found = self.file_json(host, ["folder", "put", "--root", root, *(["--replace"] if replace else []), "--json",
                                      "--", name], source, 3600, refusal=refusal)
        drop_upload(body.get("upload"))
        return found

    def folder_own(self, params, body):
        """sandbox-ai folder own --root DIR --json -- NAME...: what a sandbox wrote there as another user is yours
        again ({"changed", "skipped", "problems"}) - the app's Take ownership…, for a folder of that host."""
        root, names = clean_path(body.get("root"), "the folder"), body.get("names")
        if not isinstance(names, list) or not names or len(names) > 50:
            raise Refused(400, "names is a list of files or folders below the folder (50 at most)")
        return self.json_of(params["host"], ["folder", "own", "--root", root, "--json", "--",
                                             *(folder_name(name) for name in names)], 900, ok=(0, 1))

    BROWSE_KINDS = ("dir", "file", "link", "other")
    BROWSE_SHOWN = 1000  # entries a page is given at most (folders.BROWSE_LIMIT)

    def folder_browse(self, params, body):
        """sandbox-ai folder browse --json [--files] [--hidden] [PATH] on that host: the folders (and files) of PATH
        there ("" or absent: the HOME of its user) for the page's chooser of a path on that host - {"path", "home",
        "parent", "entries": [{"name", "kind", "size", "target", "to_dir"}], "more", "hidden", "problem", "missing",
        "selected"}. A sandbox-ai there older than 0.2.91: its listing of a place (session import --place, folders
        only, "older")."""
        host = host_name(params["host"])
        path = body.get("path")
        path = "" if path in (None, "", "~") else clean_path(path, "the folder")
        files, hidden = flag(body, "files"), flag(body, "hidden")
        args = ["folder", "browse", "--json", *(["--files"] if files else []), *(["--hidden"] if hidden else []),
                *(["--", path] if path else [])]
        try:
            found = self.json_of(host, args, 90, ok=(0,))
        except Refused as exc:
            if exc.code != "host-too-old":
                raise
            answer = self.json_of(host, ["session", "import", "-", "--place", "--json"], 90, ok=(0,),
                                  input=json.dumps({"folders": [], "list": path}))
            listing = module("transfer_folders").listing_of(answer)
            if listing is None:
                raise exc from None
            found = {"path": listing["path"], "parent": listing["parent"], "home": None, "more": listing["more"],
                     "problem": listing["problem"], "hidden": 0, "older": True,
                     "entries": [{"name": name, "kind": "dir"} for name in listing["folders"]]}
        return self.browse_answer(found)

    @classmethod
    def browse_answer(cls, found):
        """A host's listing as the page is given it: data, never trusted - absolute paths, single printable names,
        known kinds, at most BROWSE_SHOWN entries."""
        if not isinstance(found, dict) or not isinstance(found.get("entries"), list):
            raise Refused(502, "the host's answer is no listing", code="command-failed")
        a_path = lambda value: isinstance(value, str) and value.startswith("/") and value.isprintable() \
            and len(value) < 4096  # noqa: E731
        entries = []
        for entry in found["entries"][:cls.BROWSE_SHOWN]:
            name = entry.get("name") if isinstance(entry, dict) else None
            if not isinstance(name, str) or not name or "/" in name or name in (".", "..") or len(name) > 255:
                continue
            kind = entry.get("kind") if entry.get("kind") in cls.BROWSE_KINDS else "other"
            item = {"name": printable(name), "kind": kind, "exact": name.isprintable()}
            if kind == "file" and isinstance(entry.get("size"), int) and not isinstance(entry.get("size"), bool):
                item["size"] = entry["size"]
            if kind == "link":
                item["target"] = printable(str(entry.get("target") or ""))[:1000]
                item["to_dir"] = entry.get("to_dir") is True
            entries.append(item)
        answer = {"path": found["path"] if a_path(found.get("path")) else "/", "entries": entries,
                  "home": found["home"] if a_path(found.get("home")) else None,
                  "parent": found["parent"] if a_path(found.get("parent")) else None,
                  "more": bool(found.get("more")) or len(found["entries"]) > cls.BROWSE_SHOWN,
                  "hidden": found["hidden"] if isinstance(found.get("hidden"), int) else 0,
                  "problem": printable(found["problem"])[:400] if isinstance(found.get("problem"), str) else None}
        for key in ("missing",):
            if a_path(found.get(key)):
                answer[key] = found[key]
        if isinstance(found.get("selected"), str) and found["selected"].isprintable() and "/" not in found["selected"]:
            answer["selected"] = found["selected"]
        if found.get("older"):
            answer["older"] = True
        return answer

    def folder_make(self, params, body):
        """sandbox-ai folder create -- PARENT/NAME on that host: a new empty folder NAME (one name) in the folder
        PARENT the page's chooser lists; its listing again, with the new folder chosen."""
        host = host_name(params["host"])
        parent, name = clean_path(body.get("parent"), "the folder"), body.get("name")
        if not isinstance(name, str) or not name.strip() or "/" in name or name in (".", "..") \
                or not name.isprintable() or len(name.encode("utf-8", "surrogatepass")) > 255:
            raise Refused(400, "name: one folder name (no '/', not . or .., printable, at most 255 bytes)",
                          code="bad-name", params={"what": "the folder's name"})
        path = parent.rstrip("/") + "/" + name
        self.done(host, ["folder", "create", "--", path], 60)
        asked = {key: body[key] for key in ("files", "hidden") if key in body}
        found = self.folder_browse(params, {"path": parent, **asked})
        found["made"] = name
        return found

    # (session_state.import_session: a name that is taken, a workspace that is not on that machine)
    IMPORT_TAKEN = re.compile(r"there is a session ([A-Za-z0-9][A-Za-z0-9_.-]{0,39}) here already")
    IMPORT_NO_FOLDER = re.compile(r"its workspace (/[^\n]{1,1000}?) is not on this machine: say where it lies here")

    @staticmethod
    def import_lacks(host, said):
        """The refusal of an import that answered with the CLI's options (audit r4, V6), in the page's terms: a name
        that is taken - session-taken (the card's Replace, or another name in its field) -, a workspace that is not
        on that host - folder-not-there (its place there, typed in the card). None: something else."""
        taken = Api.IMPORT_TAKEN.search(said)
        if taken:
            return Refused(409, f"{host} has a session {taken[1]} already", code="session-taken",
                           params={"host": host, "name": taken[1]})
        folder = Api.IMPORT_NO_FOLDER.search(said)
        if folder:
            return Refused(409, f"its workspace {printable(folder[1])} is not on {host}", code="folder-not-there",
                           params={"host": host, "path": printable(folder[1])})
        return None

    @staticmethod
    def gc_days(value):
        if value is None:
            return []
        if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 5:
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 36500:
            raise Refused(400, "older_than is a whole number of days (0-36500), or null for the host's keep_days")
        return [f"--older-than={value}"]

    @staticmethod
    def gc_plan(found):
        """What a gc (--dry-run) result removes, as a set: ("removed", id), ("leftovers", name), ("histories", name)."""
        found = found if isinstance(found, dict) else {}
        plan = set()
        for key in ("removed", "leftovers", "histories", "servers"):
            for item in found.get(key) or []:
                ident = (item.get("id") or item.get("name") or item.get("instance")) if isinstance(item, dict) else item
                plan.add((key, str(ident)))
        return plan

    def gc_preview(self, params, body):
        """sandbox-ai gc --dry-run --json [--older-than DAYS]: what a clean-up would remove (nothing is)."""
        return self.json_of(params["host"], ["gc", "--dry-run", "--json", *self.gc_days(params.get("days"))], 120)

    def gc(self, params, body):
        """sandbox-ai gc --json [--older-than DAYS]: the clean-up itself (asked first: the page shows the preview).
        With "expected" (what the preview showed: {"removed": [ids], "leftovers": [names], "histories": [names],
        "servers": [the MCP servers nobody uses any more]})
        a dry run comes first: when it would now remove anything the preview did not show, nothing is removed
        (409), and the page shows the new preview."""
        days = self.gc_days(body.get("older_than"))
        confirmed(body, "gc")
        expected = body.get("expected")
        if expected is not None:
            if not (isinstance(expected, dict) and set(expected) <= {"removed", "leftovers", "histories", "servers"}
                    and all(isinstance(v, list) and len(v) <= 10000 and all(isinstance(i, str) for i in v)
                            for v in expected.values())):
                raise Refused(400, "expected is {removed: [ids], leftovers: [names], histories: [names], servers: [names]}")
            shown = {(key, item) for key, items in expected.items() for item in items}
            now = self.gc_plan(self.json_of(params["host"], ["gc", "--dry-run", "--json", *days], 120))
            more = sorted(now - shown)
            if more:
                raise Refused(409, "the clean-up would now remove more than the preview showed (" + ", ".join(
                    f"{key} {item}" for key, item in more[:10]) + (" ..." if len(more) > 10 else "")
                              + "): nothing was removed; preview it again", code="changed-meanwhile",
                              params={"host": params["host"]})
        # (exit 1 with its JSON: a full disk kept things from going - its words on stderr, a failure, never "done")
        return self.json_of(params["host"], ["gc", "--json", *days], 300, ok=(0,))

    def storage_report(self, params, body):
        """sandbox-ai gc --report --json: where the space of the kept starts is, per project and per start, by what it
        is (precious, the agent's work, caches, models, toolchains, build output); measures, removes nothing."""
        return self.json_of(params["host"], ["gc", "--report", "--json"], 330)

    def storage_check(self, params, body):
        """sandbox-ai gc --check --dry-run --json [--home NAME]: what could be freed, each with how much, its command
        and whether it is safe while starts run (nothing is applied or recorded: the page shows it)."""
        name = params.get("name")
        return self.json_of(params["host"], ["gc", "--check", "--dry-run", "--json",
                                             *(["--home", start_name(name)] if name is not None else [])], 900)

    def storage_apply(self, params, body):
        """One item of the storage check's plan: {"argv": the item's argv} run on the host (only gc's forms the plan
        names: storage_argv), asked first (the page shows the plan)."""
        confirmed(body, "storage-apply")
        return self.json_of(params["host"], [*storage_argv(body.get("argv")), "--json"], 3600, ok=(0,))

    def review_home(self, params, body):
        """sandbox-ai resume NAME --review-home --json: what changed in the start files of its kept HOME since its
        last start ({"name", "id", "state", "pending", "review": {"since", "changes": [...], "complete"} or
        null}); the page shows it before it resumes a stopped start."""
        return self.json_of(params["host"], ["resume", start_name(params["name"]), "--review-home", "--json"], 60)

    def mcp_attach(self, params, body):
        """As `sandbox-ai mcp attach NAME START [--restart]`: the MCP server connected to an agent start (kept for
        its later starts; a running one reaches it after a restart, done now with {"restart": true})."""
        name = params["name"]
        if not MCP_NAME.fullmatch(name):  # never a leading "-": read as an option of mcp attach
            raise Refused(400, "an MCP server's name is 1-32 letters, digits, '_' or '-', starting with a letter or "
                               "digit")
        start, restart = start_name(body.get("start")), body.get("restart", False)
        if not isinstance(restart, bool):
            raise Refused(400, "restart is true or false")
        confirmed(body, "mcp-restart" if restart else "mcp-attach", f"{name} to {start}")
        # ("again", "take_kept": the answers to what the restart releases again and takes in, as Resume's; a refusal -
        # its own JSON, exit status 1: the start gone meanwhile, only a restart gives it - is said, never "attached":
        # review 0.2.92 web r3)
        return self.answered(self.live_json, params["host"], ["mcp", "attach", name, start, "--json",
                                                           *(["--restart"] if restart else []),
                                                           *restart_words(body, restart)], timeout=300)

    @staticmethod
    def live_server(body):
        """The server BODY names for mcp attach|detach --live, as (its argv before START, what the question names):
        {"server": NAME} (sandbox-ai mcp list) or {"helper": AGENT} (one of AGENTS as a helper), one of
        them; never a leading "-" (read as an option there)."""
        server, helper = body.get("server"), body.get("helper")
        if (server is None) == (helper is None):
            raise Refused(400, f"name the server (server: NAME) or a helper agent (helper: {', '.join(AGENTS)})")
        if helper is not None:
            if helper not in AGENTS:
                raise Refused(400, f"a helper is one of {', '.join(AGENTS)}")
            return [f"--helper={helper}"], f"the helper {helper}"
        if not (isinstance(server, str) and MCP_NAME.fullmatch(server)):
            raise Refused(400, "an MCP server's name is 1-32 letters, digits, '_' or '-', starting with a letter or "
                               "digit")
        return [server], server

    @staticmethod
    def live_folder(body):
        """["--mount", "/work=WHAT"] for the server's /work BODY names ({"folder": "exchange" | "empty" | "workspace" |
        "workspace:ro" | "/folder:rw" ...}: mcp attach --live --mount), [] for none."""
        folder = body.get("folder")
        if folder in (None, ""):
            return []
        if not isinstance(folder, str):
            raise Refused(400, "folder is exchange, empty, workspace[:ro|rw] or an absolute folder[:ro|rw]")
        head, _, mode = folder.rpartition(":")
        word, mode = (head, mode) if mode in ("ro", "rw") else (folder, "ro")
        if word in MCP_SESSION_WORDS:
            if folder != word:
                raise Refused(400, f"{word} takes no :ro or :rw")
        elif word != "workspace":
            word = clean_path(word, "folder")
            if ":" in word or "=" in word:
                raise Refused(400, "a folder is an absolute path (no '=' or ':')")
        return ["--mount", mcp_mount_word("/work", word, mode)]

    def ready_services(self, params, body):
        """{"services": [{template, version, about, variables, built}]}: the ready services of the host (--service
        postgres ...: images templates' "ready" rows; an older sandbox-ai there: none, the free spec stays)."""
        rows = self.json_of(params["host"], ["images", "templates", "--json"], 120)
        return {"services": [{key: row.get(key) for key in ("template", "version", "about", "variables", "built")}
                             for row in rows if isinstance(row, dict) and row.get("ready") is True
                             and isinstance(row.get("template"), str)] if isinstance(rows, list) else []}

    def live_json(self, host, args, timeout=120, own=()):
        """The JSON of a live change (kits, plugins, MCP servers) - or, when the host's sandbox-ai answered with its
        refusal as JSON ({"ok": false, "error"}), that refusal as the page's: a start that is stopped or paused with
        its code (start-stopped, start-paused: the page resumes it and does the same again), never an answer that
        reads as done (live audit r6, G11). OWN: the refusal codes the caller's page reads itself (returned as they
        came)."""
        found = self.json_of(host, args, timeout=timeout)
        if isinstance(found, dict) and found.get("ok") is False and isinstance(found.get("error"), str) \
                and found.get("code") not in own:
            # (only a restart gives it - macOS takes no MCP server while it runs: the restart as the host named it,
            # for the page's "Restart with it"; never its line to copy - live round 7, H2)
            words = found.get("restart")
            if found.get("code") == "restart" and isinstance(words, list) and len(words) >= 3 and all(
                    isinstance(word, str) and word.isprintable() for word in words) \
                    and len(json.dumps(words)) <= 300:
                said = re.split(r"(?: - |: |; )?(?:restart it[^:(]*)?[:(] ?sandbox-ai ", found["error"],
                                maxsplit=1)[0].rstrip(" :;-(")
                raise Refused(409, printable(said)[:600], code="restart-needed",
                              params={"host": host_name(host), "name": words[3] if words[:2] == ["mcp", "attach"]
                                      and len(words) > 3 else words[1], "restart": json.dumps(words)})
            fix = live_fix(found)
            if found.get("code") == "fixes" and fix:
                # (what it lacks, done in a terminal of that host - sandbox-ai's own commands a step each, a host
                # package as root -, then the same again: r8 W8-3, a 502 with "... approve them first (sandbox-ai
                # plugins claude trust-hooks ...)" to copy; the commands stay here)
                ident, commands, steps = fix
                remember_said(host, ident, commands)
                # (a space before it: "sandbox-ai images: podman is not installed here" kept its words - R09)
                said = re.split(r" \(?sandbox-ai ", found["error"], maxsplit=1)[0]
                raise Refused(409, printable(said.rstrip(" :;-("))[:600], code="fix-there",
                              params={"host": host_name(host), "command": f"sandbox-ai {args[0]}", "fix": ident,
                                      "steps": steps, "commands": " && ".join(shlex.join(c) for c in commands)})
            raise self.failed(host, args, 1, "", found["error"])
        return found

    def mcp_live_attach(self, params, body):
        """sandbox-ai mcp attach NAME START --live --json (or --helper AGENT START): the server reached by the running
        start now, without a restart (kept for its later starts; asked first: mcp-attach). Its JSON says whether the
        agent sees it at once (agent_restart: "maybe" for Claude Code, "required" for Codex and OpenCode)."""
        start = start_name(params["name"])
        server, shown = self.live_server(body)
        confirmed(body, "mcp-attach", f"{shown} to {start}, now while it runs")
        folder = self.live_folder(body) if body.get("server") is not None else []
        return self.live_json(params["host"], ["mcp", "attach", *server, start, "--live", *folder, "--json"], 300)

    def mcp_live_detach(self, params, body):
        """sandbox-ai mcp detach NAME START --live --json (or --helper AGENT START): its relay in the running start
        closed now, and out of its options (asked first: mcp-detach)."""
        start = start_name(params["name"])
        server, shown = self.live_server(body)
        confirmed(body, "mcp-detach", f"{shown} from {start}")
        return self.json_of(params["host"], ["mcp", "detach", *server, start, "--live", "--json"], timeout=120)

    def kits_live_attach(self, params, body):
        """sandbox-ai kits attach START (KIT | --skill DIR | --command FILE | --agent-file FILE) --json, or with
        {"plugin": NAME@MARKETPLACE} sandbox-ai plugins attach START PLUGIN --json: given to the running start now,
        read-only (asked first: kits-attach); {"keep": true} also for its later starts, {"restart": true} its agent
        started again inside the sandbox afterwards. Its JSON says what the agent needs to see it ("reload")."""
        start = start_name(params["name"])
        keep, restart = body.get("keep", False), body.get("restart", False)
        findings = body.get("allow_findings", False)  # what the hidden-text checker finds is refused unless this
        if not isinstance(keep, bool) or not isinstance(restart, bool) or not isinstance(findings, bool):
            raise Refused(400, "keep, restart and allow_findings are true or false")
        given = [key for key in ("kit", "skill", "command", "agent_file", "plugin") if body.get(key) not in (None, "")]
        if len(given) != 1:
            raise Refused(400, "name one: kit, skill (a folder), command (a file), agent_file (a file) or plugin")
        key = given[0]
        flags = [*(["--keep"] if keep else []), *(["--restart"] if restart else []),
                 *(["--allow-findings"] if findings else []), "--json"]
        if key == "plugin":
            plugin = body["plugin"]
            if not (isinstance(plugin, str) and PLUGIN_ID.fullmatch(plugin)):
                raise Refused(400, "a plugin is NAME@MARKETPLACE", code="bad-plugin")
            confirmed(body, "kits-attach", f"the plugin {plugin} to {start}, now while it runs")
            return self.live_json(params["host"], ["plugins", "attach", start, plugin, *flags], 900)
        if key == "kit":
            value = body["kit"] if body["kit"] == "default" else kit_name(body["kit"])
            argv = ["kits", "attach", start, value]
        else:
            value = clean_path(body[key], key)
            argv = ["kits", "attach", start, f"--{key.replace('_', '-')}={value}"]
        confirmed(body, "kits-attach", f"{key.replace('_', ' ')} {value} to {start}, now while it runs")
        return self.live_json(params["host"], [*argv, *flags], 300)

    def kits_live_detach(self, params, body):
        """sandbox-ai kits detach START NAME [--kind KIND] --json, or with {"plugin"} sandbox-ai plugins detach START
        PLUGIN --json: what attach gave the running start out of it again (and of its later starts where it was
        kept). Asked first: kits-detach."""
        start = start_name(params["name"])
        restart = body.get("restart", False)
        if not isinstance(restart, bool):
            raise Refused(400, "restart is true or false")
        flags = [*(["--restart"] if restart else []), "--json"]
        if body.get("plugin") not in (None, ""):
            plugin = body["plugin"]
            if not (isinstance(plugin, str) and PLUGIN_ID.fullmatch(plugin)):
                raise Refused(400, "a plugin is NAME@MARKETPLACE", code="bad-plugin")
            confirmed(body, "kits-detach", f"the plugin {plugin} from {start}")
            return self.live_json(params["host"], ["plugins", "detach", start, plugin, *flags], timeout=120)
        name, kind = body.get("name"), body.get("kind")
        if not (isinstance(name, str) and LIVE_ENTRY.fullmatch(name)):
            raise Refused(400, "name is the skill, subagent or command (its file name), or the kit")
        if kind not in (None, "", "skills", "agents", "commands", "prompts"):
            raise Refused(400, "kind is skills, agents, commands or prompts")
        # One part of a kit kept for the later starts: the CLI asks which (only this run, or the whole kit) and the
        # page passes the answer (review 2026-12-02 r5-5: it never could, and showed the refusal only).
        part = body.get("part")
        if part not in (None, "", "this-run", "whole-kit"):
            raise Refused(400, "part is this-run or whole-kit")
        confirmed(body, "kits-detach", f"{name} from {start}")
        # (its refusal - one part of a kept kit asks --this-run or --whole-kit - is the page's question, never an
        # answer that reads as "taken out": review 092 web r2, F2)
        return self.live_json(params["host"], ["kits", "detach", start, name, *([f"--kind={kind}"] if kind else []),
                                               *([f"--{part}"] if part else []), *flags], timeout=120)

    def agent_restart(self, params, body):
        """sandbox-ai kits restart-agent START --json: the agent of the running start started again in its tmux window,
        inside the sandbox (its network, MCP servers and kits stay; the conversation continues). Asked first:
        agent-restart."""
        start = start_name(params["name"])
        confirmed(body, "agent-restart", start)
        # (the human looked at the workspace's changed agent settings it named, and starts it again all the same)
        # ... and exactly the changes it was shown ("changes_digest", the refusal's "digest"): one the agent added or
        # wrote again while the list was read is named instead of accepted unseen (security review 092 r3, T1); a host
        # before 0.2.92 names no digest, the page then sends none
        digest = body.get("changes_digest")
        if digest is not None and not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise Refused(400, "changes_digest is the refusal's digest (64 hex digits)")
        accept = [] if body.get("accept_workspace_changes") is not True else \
            ["--accepted-changes", digest] if digest else ["--accept-workspace-changes"]
        # (refused for the agent settings changed in the workspace: {"ok": false, "code": "workspace-changes",
        # "changes"} for the page, which names them and starts it again only when asked; any other refusal is said -
        # never "started again": review 092 web r2, F3)
        found = self.live_json(params["host"], ["kits", "restart-agent", start, *accept, "--json"], timeout=120,
                               own=("workspace-changes",))
        if isinstance(found, dict) and found.get("ok") is False:
            listed = found.get("changes") if isinstance(found.get("changes"), list) else []
            changes = [{"path": printable(str(c.get("path") or ""))[:300],
                        "change": printable(str(c.get("change") or ""))[:40]} for c in listed[:50] if isinstance(c, dict)]
            digest = found.get("digest") if isinstance(found.get("digest"), str) and \
                re.fullmatch(r"[0-9a-f]{64}", found["digest"]) else None
            return {"ok": False, "code": "workspace-changes", "error": printable(str(found["error"]))[:1200],
                    "changes": changes, **({"digest": digest} if digest else {})}
        return found

    # -- more agents while a start runs: their JSON as sandbox-ai gives it ({"ok": false, "error", "code", "restart"}
    # when it refuses: the page says it, and offers the restart it names only on the human's word) --

    def agents_json(self, host, args, timeout=600):
        status, out, err = self.run(host, args, timeout)
        try:
            found = json.loads(out)
        except (ValueError, RecursionError):
            found = None
        if isinstance(found, dict):
            # (an agent whose image is not built: "build", the words of its build, as a live browser's refusal has
            # them - the page builds it right there and adds the agent again; dead-end round 2, W8)
            missing = IMAGE_MISSING_SAID.search(str(found.get("error") or "")) if found.get("ok") is False else None
            if missing and not found.get("build"):
                found = {**found, "build": ["build", missing[1].split()[-1]]}
            return found
        raise self.failed(host, args, status, out, err)

    @staticmethod
    def agent_of(body, key="agent"):
        agent = body.get(key)
        if agent not in AGENTS:
            raise Refused(400, f"{key} is one of {', '.join(AGENTS)}")
        return agent

    def agents_list(self, params, body):
        """sandbox-ai agents list START --json: its agents, its team, what it can take."""
        return self.agents_json(params["host"], ["agents", "list", "--json", "--", start_name(params["name"])], 120)

    def parts_list(self, params, body):
        """sandbox-ai session parts START --json: what runs for it now, part by part (read only)."""
        return self.agents_json(params["host"], ["session", "parts", "--json", "--", start_name(params["name"])], 120)

    def agents_add(self, params, body):
        """sandbox-ai agents add START AGENT [--helper] [--dry-run] [--restart [ANSWERS]] --json: {"agent", "helper",
        "dry_run", "restart", "again", "take_kept"}. Its dry run is a read; the add (and a restart) is asked first:
        agents-add. A restart takes the page's answers as Restart does (restart_words): without a terminal
        nobody else asks them (review 2026-12-21 R2-2)."""
        start, agent = start_name(params["name"]), self.agent_of(body)
        flags = {key: body.get(key, False) for key in ("helper", "dry_run", "restart", "provider", "yes")}
        if not all(isinstance(value, bool) for value in flags.values()):
            raise Refused(400, "helper, dry_run, restart, provider and yes are true or false")
        # A helper in a run with --llm: another model of its server (model), or its own provider (provider) - the
        # human's choice, asked on the page first (yes answers what sandbox-ai would ask).
        model = body.get("model")
        if model is not None and not (isinstance(model, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,127}",
                                                                              model)):
            raise Refused(400, "model is a model name of the run's LLM server")
        if (model or flags["provider"] or flags["yes"]) and not flags["helper"]:
            raise Refused(400, "model, provider and yes are for a helper")
        if not flags["dry_run"]:
            confirmed(body, "agents-add", f"{agent} to {start}" + (" (restarted with it)" if flags["restart"] else "")
                      + (" (with its own provider)" if flags["provider"] else ""))
        words = [f"--{key.replace('_', '-')}" for key, value in flags.items() if value]
        words += ["--model", model] if model else []
        words += restart_words(body, flags["restart"])
        return self.answered(self.agents_json, params["host"], ["agents", "add", *words, "--json", "--", start, agent],
                             900)

    def browser_start(self, params, body):
        """sandbox-ai browser start START [KIND] [--control C] --json: {"kind": chromium|firefox|torbrowser, "control":
        human|agent|both} (each optional: the start's own, else Chromium for you). Its JSON as sandbox-ai gives it -
        {"ok": false, "error", "code", "restart", "build"} when it refuses; the page says it and names the command
        that helps. The desktop app shows the browser (the web interface has no display of it). Asked first:
        browser-start."""
        start = start_name(params["name"])
        kind, control = body.get("kind"), body.get("control")
        if kind not in (None, "", "chromium", "firefox", "torbrowser"):
            raise Refused(400, "kind is chromium, firefox or torbrowser")
        if control not in (None, "", "human", "agent", "both"):
            raise Refused(400, "control is human, agent or both")
        confirmed(body, "browser-start", f"{kind or 'its own (else chromium)'} for {start}"
                  + (f", driven by {control}" if control else ""))
        return self.agents_json(params["host"], ["browser", "start", *([f"--control={control}"] if control else []),
                                                 "--json", "--", start, *([kind] if kind else [])], 600)

    def browser_stop(self, params, body):
        """sandbox-ai browser stop START --json: the browser beside a running start ended (its container; the start
        runs on). Its JSON as sandbox-ai gives it."""
        name = start_name(params["name"])
        confirmed(body, "browser-stop", f"the browser beside {name}")
        return self.live_json(params["host"], ["browser", "stop", "--json", "--", name], 120)  # (refused: said, F4)

    def service_add(self, params, body):
        """sandbox-ai service add START SPEC --json: {"spec": NAME[:KEY=VALUE,...]} as --service takes it (sandbox-ai
        checks it as a start does). Its JSON as sandbox-ai gives it ({"ok": false, "error", "code", "restart"})."""
        spec = body.get("spec")
        if not (isinstance(spec, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}(?::[!-~]{1,3900})?", spec)):
            raise Refused(400, "spec is NAME[:KEY=VALUE,...] as --service takes it")
        confirmed(body, "service-add", f"{spec.split(':', 1)[0]} to {start_name(params['name'])}")
        found = self.agents_json(params["host"], ["service", "add", "--json", "--", start_name(params["name"]), spec],
                                 900)
        # (a host before 0.2.89 knows no cap= files= filter= cmd= entrypoint=: its update offered - host-too-old)
        used = [key for key in ("cap", "files", "filter", "cmd", "entrypoint")
                if re.search(rf"(?:^[a-z0-9-]+:|,){key}=", spec)]
        error = str(found.get("error") or "") if found.get("ok") is False else ""
        if used and "KEY one of" in error and not all(re.search(rf"\b{key}\b", error.split("KEY one of", 1)[1])
                                                      for key in used):
            raise too_old(params["host"], None, "--service " + " ".join(f"{key}=" for key in used), "0.2.89")
        return found


    def service_remove(self, params, body):
        """sandbox-ai service remove START NAME --json: a service added while it runs, ended."""
        name = body.get("name")
        if not (isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", name)):
            raise Refused(400, "name is a service's name")
        return self.agents_json(params["host"], ["service", "remove", "--json", "--", start_name(params["name"]),
                                                 name], 300)

    def service_restart(self, params, body):
        """sandbox-ai service restart START NAME --json: a service of the running start started again."""
        name = body.get("name")
        if not (isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", name)):
            raise Refused(400, "name is a service's name")
        # (a refusal - the start stopped meanwhile, no such service - is said, never "restarted": review 092 web r2)
        return self.live_json(params["host"], ["service", "restart", "--json", "--", start_name(params["name"]),
                                               name], 300)

    def service_files(self, params, body):
        """sandbox-ai service files START --json: the files the start's services wrote (files=: the pcap service's
        captures); each comes down through GET .../starts/NAME/service-file?name=FILE."""
        return self.live_json(params["host"], ["service", "files", "--json", "--", start_name(params["name"])], 120)

    def service_logs(self, params, body):
        """sandbox-ai logs START --service NAME --lines N --json: what the service's container wrote."""
        name, lines = body.get("name"), body.get("lines", 200)
        if not (isinstance(name, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,23}", name)):
            raise Refused(400, "name is a service's name")
        if type(lines) is not int or not 0 < lines <= 5000:
            raise Refused(400, "lines is 1 to 5000")
        return self.live_json(params["host"], ["logs", start_name(params["name"]), "--service", name, "--lines",
                                               str(lines), "--json"], 120)

    def agents_remove(self, params, body):
        """sandbox-ai agents remove START AGENT [--helper] --json: an agent added while it runs, ended."""
        start, agent = start_name(params["name"]), self.agent_of(body)
        helper = body.get("helper", False)
        if not isinstance(helper, bool):
            raise Refused(400, "helper is true or false")
        return self.agents_json(params["host"], ["agents", "remove", *(["--helper"] if helper else []), "--json",
                                                 "--", start, agent], 120)
