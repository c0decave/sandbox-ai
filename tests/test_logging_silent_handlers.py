"""No failure swallowed without a word (logging review 0.2.88): an `except Exception:` (or BaseException, or a bare
`except:`) that only passes, continues or returns a constant must say why on its own line - `# noqa: BLE001 - REASON`
or `# (REASON)` - where it is the right thing (a log line that must never fail, a listing that goes on without one
source); what is not, logs (launchlog's LOG, the app's applog.swallowed) or raises. And `contextlib.suppress(Exception)`
without a reason may not spread: the count of each file is held (SUPPRESS_HELD) and only goes down.

sandbox/builtin (the kits' own scripts, third-party) is not sandbox-ai's code: left out."""
import ast
import collections
import functools
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (ROOT / "sandbox", ROOT / "projects" / "sandbox-ai-app" / "sandbox_ai_app")
LEFT_OUT = (ROOT / "sandbox" / "builtin",)
BROAD = {"Exception", "BaseException"}
REASON = re.compile(r"#\s*(?:noqa(?::\s*[A-Z]+\d+(?:\s*,\s*[A-Z]+\d+)*)?\s*-?\s*)?(?P<reason>.*)$")


def files():
    for source in SOURCES:
        for path in sorted(source.rglob("*.py")):
            if not any(part in path.parents for part in LEFT_OUT):
                yield path


def key(path):
    """PATH as SUPPRESS_HELD names it: below sandbox/ as it is, the app's with app/ before it."""
    for prefix, source in zip(("", "app/"), SOURCES):
        if source in path.parents:
            return prefix + str(path.relative_to(source))
    return str(path)


def caught(node):
    if node is None:
        return {"<bare>"}
    if isinstance(node, ast.Tuple):
        return set().union(*(caught(element) for element in node.elts))
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, ast.Attribute):
        return {node.attr}
    return {"?"}


def constant(value):
    if value is None or isinstance(value, ast.Constant):
        return True
    if isinstance(value, (ast.List, ast.Tuple, ast.Set)):
        return all(constant(element) for element in value.elts)
    if isinstance(value, ast.Dict):
        return all(constant(element) for element in (*value.keys, *value.values) if element is not None)
    return False


def silent(body):
    """BODY does nothing with what failed: pass, continue, break, a constant returned or assigned."""
    for statement in body:
        if isinstance(statement, (ast.Pass, ast.Continue, ast.Break)):
            continue
        if isinstance(statement, ast.Return) and constant(statement.value):
            continue
        if isinstance(statement, ast.Assign) and constant(statement.value):
            continue
        if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
            continue
        return False
    return True


def reason(lines, *numbers):
    """The reason a comment on one of the lines NUMBERS gives (noqa codes and the dash taken off), else ""."""
    for number in numbers:
        line = lines[number - 1] if 0 < number <= len(lines) else ""
        if "#" in line:
            found = REASON.search(line[line.index("#"):])
            text = found.group("reason").strip(" -()") if found else ""
            if len(re.findall(r"\w+", text)) >= 2:
                return text
    return ""


@functools.lru_cache(maxsize=None)
def scanned():
    """([path:line: handler] of the broad handlers that swallow without a reason, {file: count} of the
    `with contextlib.suppress(Exception|BaseException)` without a reason on its line): each file read once, its tree
    not kept (all of them held at once: a GiB)."""
    found, counts = [], collections.Counter()
    for path in files():
        text = path.read_text()
        lines = text.splitlines()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.ExceptHandler):
                if caught(node.type) & (BROAD | {"<bare>"}) and silent(node.body) and \
                        not reason(lines, node.lineno, node.body[0].lineno):
                    found.append(f"{path.relative_to(ROOT)}:{node.lineno}: {lines[node.lineno - 1].strip()}")
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    call = item.context_expr
                    name = getattr(call.func, "attr", getattr(call.func, "id", None)) if isinstance(call, ast.Call) \
                        else None
                    if name == "suppress" and set().union(*(caught(a) for a in call.args)) & BROAD and \
                            not reason(lines, node.lineno):
                        counts[key(path)] += 1
    return found, dict(counts)


def silent_handlers():
    """[(path, line)] of the broad handlers that swallow without a reason."""
    return scanned()[0]


def suppressed_without_reason():
    """{file: count} of `with contextlib.suppress(Exception|BaseException)` without a reason on its line."""
    return scanned()[1]


def test_no_broad_handler_swallows_without_a_reason():
    found = silent_handlers()
    assert not found, ("these swallow every error without a word: log it (LOG.debug/warning, applog.swallowed) or "
                       "say why on the line (# noqa: BLE001 - REASON):\n" + "\n".join(found))


# What each file had when the count was taken (0.2.88); a file not named: none. Lower it when you take one out.
SUPPRESS_HELD = {"activity_01_records_parsers_sources.py": 1, "agents_live.py": 3,
    "approvals_02_answers_notifications.py": 3, "artex_web_proxy.py": 1, "board_bundle.py": 2,
    "bridge_01_state_grant_commands_files.py": 8, "bridge_02_broker_command.py": 4, "bridge_remote.py": 12,
    "browser_live.py": 2, "canary.py": 8, "checkpoints.py": 1, "credrefs.py": 2, "doctor.py": 1, "images.py": 2,
    "launcher_03_fixes_mcp_checks.py": 1, "launcher_04_validate_telemetry_logins.py": 1,
    "launcher_05_codex_config_logins.py": 2, "launcher_07_limits_traffic_environment.py": 2,
    "launcher_08_pods_processes_bwrap.py": 5, "launchlog.py": 1,
    "limits.py": 5, "llm_04_harness_files_cli.py": 1, "llm_tunnel.py": 1, "main.py": 5,
    "mcp_02_mounts_images_catalog.py": 1, "mcp_04_start_attach.py": 5, "mcp_05_list_logs_watch.py": 2,
    "mcp_change.py": 3, "mcp_egress.py": 7, "mcp_rootfs.py": 1, "mcp_session_egress.py": 4, "mode_cmd.py": 4,
    "modes.py": 1, "monitor.py": 2, "net_01_runs_cut_orphans_resolve.py": 4, "notify.py": 3, "package_update.py": 1,
    "packages.py": 2, "report.py": 14, "runtime_01_terminal_shell_mcp.py": 3,
    "runtime_02_mcp_seccomp_isolation.py": 5, "runtime_03_nested_logging.py": 6, "runtime_04_proxy_memory_tls.py": 7,
    "runtime_05_spend_websocket.py": 4, "runtime_08_llm_traffic_packages_dns.py": 1,
    "runtime_10_proxy_exchange.py": 2, "runtime_11_proxy_server.py": 3, "runtime_12_rules_hooks_nft.py": 1,
    "runtime_13_mode_killswitch_control.py": 2, "runtime_14_approvals_publish.py": 3,
    "runtime_15_secret_guard_untrusted.py": 1, "runtime_16_tcp_capture.py": 1, "runtime_17_udp_relay.py": 1,
    "runtime_18_quic.py": 2, "runtime_19_name_follow.py": 7, "runtime_21_package_guard.py": 1, "safeguards.py": 7,
    "schedule.py": 6, "secret_env_live.py": 6, "secret_store.py": 3, "services.py": 1, "session_state.py": 2,
    "sessions_01_records_launch_reap.py": 3, "spend.py": 7, "ssh_key_agent.py": 7, "ssh_proxy.py": 5,
    "ssh_proxy_server.py": 14, "starts_01_names_history_gc.py": 1, "starts_02_packs_list_commands.py": 2,
    "update_all.py": 2, "updates.py": 3, "vpn_runtime_02_runner_mcp_egress_dns_tls.py": 1,
    "webui_04_api_starts_agents.py": 1, "webui_05_server_handler_cli.py": 4, "app/backend_01_core.py": 1,
    "app/backend_02_projects_hosts.py": 1, "app/board_view_03_images.py": 1, "app/host_shell.py": 1,
    "app/mcp_fields.py": 1, "app/ran.py": 1, "app/ui_mcp.py": 2}


def test_suppress_exception_without_a_reason_does_not_spread():
    counts = suppressed_without_reason()
    grown = {name: (count, SUPPRESS_HELD.get(name, 0)) for name, count in counts.items()
             if count > SUPPRESS_HELD.get(name, 0)}
    assert not grown, ("contextlib.suppress(Exception) without a reason on its line, more than before (file: now, "
                       "held): log what fails or say why (# REASON):\n" +
                       "\n".join(f"{name}: {now} > {held}" for name, (now, held) in sorted(grown.items())))
