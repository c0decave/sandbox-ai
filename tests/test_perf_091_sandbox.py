"""Performance + RAM rounds of 0.2.91 (inside the sandbox): what sandbox-ai itself runs there for the life of a session.

The terminal's two relays (attach, shell) start from runtime_00_terminal_relay.py alone, not from runtime.py: in a
sandbox runtime.py's parts are compiled from their source at every start (part_code), so each relay took ~330 ms of
CPU and held ~36 MiB for the session's life (measured: 2026-12-30, Python 3.11); from its own file ~45 ms and
~15 MiB. runtime.py's own terminal entry points (a sandbox started before, macOS's `podman exec` of every attach and
shell) run part 0 alone (~57 ms instead of ~346 ms). Counts and bounds with headroom, never a timing."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
SANDBOX = ROOT / "sandbox"
spec = importlib.util.spec_from_file_location("sandbox_runtime_perf_091_sandbox", SANDBOX / "runtime.py")
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

PART = "runtime_00_terminal_relay.py"


def wait_for(path, process):
    for _ in range(500):
        if path.exists() or process.poll() is not None:
            break
        time.sleep(0.02)
    assert path.exists(), f"the relay did not listen (status {process.poll()})"


def status(pid):
    values = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        name, _, value = line.partition(":")
        values[name] = value.strip()
    return values


def test_the_sessions_script_starts_both_relays_from_their_own_file():
    script = rt.tmux_command(["codex"], detached=True, sealed=(3, 4))[2]
    starts = [line for line in script.splitlines() if "-relay" in line]
    assert len(starts) == 2 and all(f"/usr/bin/python3 -I -S /sandbox/{PART} --internal-" in line for line in starts)
    assert "/sandbox/runtime.py --internal-attach-relay" not in script
    assert "/sandbox/runtime.py --internal-shell-relay" not in script
    assert rt.TERMINAL_RELAY_PATH == f"/sandbox/{PART}" and rt.PARTS[0] == PART


@pytest.mark.skipif(not Path("/proc/self/status").exists(), reason="reads /proc (Linux)")
def test_a_relay_runs_from_its_file_alone_small_and_serves(tmp_path):
    """The file alone in a folder (nothing of runtime.py beside it): the shell relay listens, runs a command for a
    client, and its process stays small (36 MiB from runtime.py; ~15 MiB from its own file)."""
    lone = tmp_path / "lone"
    lone.mkdir()
    shutil.copy(SANDBOX / PART, lone / PART)
    work = tmp_path / "work"
    work.mkdir()
    path = tmp_path / "shell.sock"
    server = subprocess.Popen([sys.executable, "-I", "-S", str(lone / PART), "--internal-shell-relay", str(path)],
                              cwd=work)
    try:
        wait_for(path, server)
        done = subprocess.run([sys.executable, "-I", "-S", str(SANDBOX / "runtime.py"), "--internal-shell-client",
                               str(path), "pipe", "sh", "-c", "echo out; echo err >&2; exit 5"],
                              capture_output=True, timeout=30)
        assert (done.returncode, done.stdout, done.stderr) == (5, b"out\n", b"err\n")
        rss = int(status(server.pid)["VmRSS"].split()[0]) >> 10
        assert rss < 26, f"the shell relay holds {rss} MiB"
    finally:
        server.kill()
        server.wait()


def test_the_attach_relay_from_its_file_refuses_what_is_not_its_entry(tmp_path):
    for argv in ([], ["--internal-attach-relay"], ["--internal-shell-client", "x", "pipe"], ["--internal-bootstrap"]):
        done = subprocess.run([sys.executable, "-I", "-S", str(SANDBOX / PART), *argv], capture_output=True,
                              text=True, timeout=30)
        assert done.returncode == 2 and "internal entry point" in done.stderr, argv
    done = subprocess.run([sys.executable, "-I", "-S", str(SANDBOX / PART), "--internal-attach-relay", "fd:999"],
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 1 and done.stderr.startswith("agent-sandbox: ")  # (as runtime.py says an OSError)


def test_runtime_py_runs_part_0_alone_for_the_terminals_entry_points(tmp_path):
    """runtime.py beside its two small modules and part 0 only: its terminal entry points work (no other part is
    read), every other entry point still needs all of them (test_runtime_parts: a missing part is an error)."""
    for name in ("runtime.py", "agent_helpers.py", "mcp_bridge.py", PART):
        shutil.copy(SANDBOX / name, tmp_path / name)
    probe = subprocess.run([sys.executable, "-I", "-S", str(tmp_path / "runtime.py"), "--internal-attach-probe",
                            str(tmp_path / "none.sock")], capture_output=True, text=True, timeout=30)
    full = subprocess.run([sys.executable, "-I", "-S", str(SANDBOX / "runtime.py"), "--internal-attach-probe",
                           str(tmp_path / "none.sock")], capture_output=True, text=True, timeout=30)
    assert (probe.returncode, probe.stdout, probe.stderr) == (full.returncode, full.stdout, full.stderr)
    assert "runtime_01" not in probe.stderr
    other = subprocess.run([sys.executable, "-I", "-S", str(tmp_path / "runtime.py"), "--internal-control-client"],
                           capture_output=True, text=True, timeout=30)
    assert other.returncode != 0 and rt.PARTS[1] in other.stderr


def test_part_0_needs_nothing_of_the_other_parts():
    """Every name part 0 uses is its own or a builtin: it runs alone (the relays) and first (runtime.py's parts)."""
    import ast
    import builtins
    import symtable
    source = (SANDBOX / PART).read_text()
    own = set(dir(builtins)) | {"__file__", "__name__"}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            own.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            own |= {(alias.asname or alias.name).split(".")[0] for alias in node.names}
        else:
            own |= {name.id for name in ast.walk(node) if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)}
            own |= {handler.name for handler in ast.walk(node) if isinstance(handler, ast.ExceptHandler) and handler.name}
    used = set()

    def walk(table):
        used.update(symbol.get_name() for symbol in table.get_symbols()
                    if symbol.is_global() or table.get_type() == "module" and symbol.is_referenced())
        for child in table.get_children():
            walk(child)
    walk(symtable.symtable(source, PART, "exec"))
    assert not used - own
    assert os.path.getsize(SANDBOX / PART) < 128 << 10  # (a tenth of runtime.py's parts: what makes it quick)


# --- RAM round: the ready database services' defaults (their data and logs are in a tmpfs: the service's memory) ---
#
# Measured on podman machine (aarch64, 2026-12-30), each started as sandbox-ai starts it (tmpfs data, its memory=),
# idle after a minute (podman stats, which counts the tmpfs): MySQL 668 -> ~350 MiB (the Performance Schema 224 MiB,
# redo log 100 MiB), MariaDB 266 -> 182 MiB (ib_logfile0 96 MiB), MongoDB 318 -> ~140 MiB (WiredTiger's journal:
# two files of 100 MiB), ClickHouse grew ~10 MB a minute idle (its per-second system tables and its trace log, ~100
# MB of tmpfs after 20 minutes, 167 -> 399 MiB) and holds ~9 MB, ~140 MiB, steady after 13 minutes now.

IMAGES = SANDBOX / "service-images"


def load_services():
    spec = importlib.util.spec_from_file_location("sandbox_services_perf_091_sandbox", SANDBOX / "services.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def option(text, name):
    for line in text.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == name:
            return value.strip()
    return None


def megabytes(value):
    return int(value[:-1]) * {"K": 1 / 1024, "M": 1, "G": 1024}[value[-1].upper()]


def test_mysql_and_mariadb_bring_their_small_defaults_in_the_image():
    for kind, section, settings in (("mysql", "[mysqld]", {"innodb-redo-log-capacity": 32}),
                                    ("mariadb", "[mariadb]", {"innodb-log-file-size": 16})):
        containerfile = (IMAGES / kind / "Containerfile").read_text()
        assert "\nCOPY sandbox-ai.cnf /etc/mysql/conf.d/sandbox-ai.cnf\n" in containerfile, kind
        cnf = (IMAGES / kind / "sandbox-ai.cnf").read_text()
        assert section in cnf.splitlines(), kind
        for name, most in settings.items():
            assert megabytes(option(cnf, name)) <= most, (kind, name)
    assert option((IMAGES / "mysql" / "sandbox-ai.cnf").read_text(), "performance-schema") == "OFF"


def test_mongodb_starts_with_small_journal_files_and_yours_replaces_them():
    services = load_services()
    spec = services.template_info("mongodb")["spec"]
    assert services.parse_spec(f"mongodb:{spec}")["cmd"] == \
        ["mongod", "--wiredTigerEngineConfigString=log=(file_max=16MB)"]
    mine = services.parse_spec(services.with_template("mongodb:cmd=mongod --quiet", "mongodb"))
    assert mine["cmd"] == ["mongod", "--quiet"]


def test_clickhouse_keeps_no_per_second_system_tables_and_no_trace_log():
    import xml.etree.ElementTree as ElementTree
    containerfile = (IMAGES / "clickhouse" / "Containerfile").read_text()
    assert "\nCOPY sandbox-ai-logs.xml /etc/clickhouse-server/config.d/sandbox-ai-logs.xml\n" in containerfile
    root = ElementTree.parse(IMAGES / "clickhouse" / "sandbox-ai-logs.xml").getroot()
    assert root.tag == "clickhouse" and root.findtext("logger/level") == "information"
    removed = {child.tag for child in root if child.get("remove") == "1"}
    assert {"metric_log", "asynchronous_metric_log", "trace_log", "text_log"} <= removed
    # What the agent does stays recorded: its queries and its tables' parts.
    assert not removed & {"query_log", "part_log", "processors_profile_log"}


def test_postgres_holds_its_wal_small_and_yours_replaces_it():
    """PostgreSQL's WAL may grow to max_wal_size (1 GB by default) before a checkpoint recycles it: in its data
    folder's tmpfs, within the service's 512 MiB, a bulk write of ~200 MB had the server killed (measured: podman
    machine, 400k rows inserted, half again, a third updated - killed; with 64MB: done, WAL 64 MiB, 423 MiB in all)."""
    services = load_services()
    spec = services.template_info("postgres")["spec"]
    cmd = services.parse_spec(f"postgres:{spec}")["cmd"]
    assert cmd[0] == "postgres" and "max_wal_size=64MB" in cmd and "min_wal_size=32MB" in cmd
    assert services.parse_spec(f"postgres:{spec}")["memory"] == services.default_service("postgres")["memory"]
    mine = services.parse_spec(services.with_template("postgres:cmd=postgres -c fsync=off", "postgres"))
    assert mine["cmd"] == ["postgres", "-c", "fsync=off"]
