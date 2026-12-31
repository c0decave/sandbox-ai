"""The small file reads the launcher and the commands that only look at your settings share: the bounded read of a
configuration file (regular, no symlink), the place of your defaults and of the administrator's policy file. A command
that needs no more than these (`outdated`, asking the security mode) loads this file instead of the launcher
(agent_sandbox.py, 2 MB, ~120 ms of imports); agent_sandbox.py re-exports the same objects, so there is one
implementation. The policy's checks stay in agent_sandbox.load_policy: nothing here judges a policy."""
import os
from pathlib import Path
import stat

CONFIG_LIMIT = 1 << 20
POLICY_FILE = Path("/etc/sandbox-ai/policy.json")
DEFAULTS_KEYS = {"version", "subnet", "subnet6", "mode", "canaries", "keep_days", "telemetry", "preset_dirs",
                 "safeguard_mute", "name_style", "desktop_notifications", "loop_guard", "llm_traffic",
                 "llm_traffic_limit", "file_reads", "log_days", "connection_bodies", "ask_timeout",
                 "monitor_interval", "budget", "login", "checkpoint_start", "checkpoint_every", "checkpoint_mounts",
                 "checkpoint_days", "checkpoint_count", "checkpoint_gb", "checkpoint_exclude", "update_mode",
                 "update_window", "update_source", "hide_secrets",
                 # true: the records (connection log, LLM traffic, MCP calls, processes, Activity) are redacted
                 "redact_activity",
                 # the connection log's answers (the Connections page's Response pane): the KiB of a body kept (1 to
                 # 65536, default 512), whether images, video and audio are stored too, and the TLS proxy's debug record
                 "response_body_limit", "response_media", "tls_debug",
                 # the KiB of each direction of a connection that is no HTTP the proxy captures (0: none; default 256)
                 "tcp_capture_limit",
                 # the MiB of one run's captures of a pcap service (--service pcap; services.PCAP_LIMIT_DEFAULT)
                 "pcap_limit",
                 # the folder of your own privacy rules (privacy.py) for every start without --privacy-rules
                 "privacy_rules",
                 # which writes the privacy check's warnings are asked about (--privacy-writes): every, publish
                 "privacy_writes",
                 # what runs and has an update (outdated.py): off, notify (the default), ask, auto
                 "mcp_update_mode", "toolchain_update_mode",
                 # false: a start does not update its catalog MCP servers to the image their signed catalog pins
                 "mcp_auto_update",
                 # the storage check and its automatic rules (storage.py: Settings > Storage in the app)
                 "storage_check", "storage_threshold_gb", "storage_growth_gb", "storage_caches_days",
                 "storage_compact_days", "storage_pack_days", "storage_logs_days", "package_min_age_days",
                 # false: the download caches of a kept HOME are not dropped by themselves (state_classes.py)
                 "prune_caches",
                 # one decision per kind of question (--decide): {"young-packages": "allow", "pushes": "deny"}
                 "decide",
                 # the CA files of the servers whose certificate the system does not trust (--upstream-ca): {HOST: FILE}
                 "upstream_ca",
                 # mirrors and registries of your own for the package guard (--package-registry): {HOST[/PREFIX]: ECOSYSTEM}
                 "package_registries",
                 # the pentest profile of every start (--pentest-profile), by name (pentest_profiles.py)
                 "pentest_profile",
                 # the instructions of every start (--instructions): a prompt of the library by name, or a file
                 "instructions",
                 # what a start lacks (fixes.py): one question for everything (all, the default) or one per fix (each)
                 "fix_questions",
                 # the agent's intro (intro.py): false starts without it (--intro turns it on for a start)
                 "agent_intro",
                 # what a run got that its project file lacks, when it is stopped (keep.py): ask, save or off
                 "keep_at_stop",
                 # what the last run released for the run, at a resume (keep.py): ask, yes or off
                 "again_at_resume",
                 # an address released because its name is (--address-by-name): verified (the default) or ask
                 "address_by_name",
                 # the way out of egress-all MCP servers (session, the default, or internet) and the TLS name check of
                 # their connections (true; default false): mcp_egress.settings reads them at each connection
                 "mcp_egress_default", "mcp_tls_check",
                 # the DNS blocklists of a start without --dns-lists: false (none) or a list of ids (else the ticked ones)
                 "dns_lists",
                 # the copy of the known malicious packages (packages.py): daily (the default: built at the
                 # installation, refreshed once a day by the update timer) or off
                 "packages_sync",
                 # the images in use rebuilt by the update timer when a rebuild is advised (image_refresh.py): daily
                 # (the default) or off
                 "images_refresh",
                 # the limits an account or key has left (limits.py): {"passive", "warn", "interval", "poll", ...}
                 "usage_limits"}


def defaults_file():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / "defaults.json"


def read_config_bytes(path, limit=CONFIG_LIMIT):
    """Contents of a regular, non-symlink file of bounded size, read once."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        if exc.errno == 40:  # ELOOP: the final component is a symlink
            raise ValueError(f"{path} is a symlink; refusing to use it as a configuration") from None
        raise
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"{path} is not a regular file")
        chunks, size = [], 0
        while chunk := os.read(fd, 65536):
            size += len(chunk)
            if size > limit:
                raise ValueError(f"{path} is larger than {limit} bytes")
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def no_policy_file(path=None):
    """True when there is no policy file at PATH (the administrator's): load_policy answers {} for exactly that, so a
    caller that would only read a key of it can skip the launcher. Anything else (a file, a broken one, an error) is
    False: only load_policy judges those."""
    try:
        os.lstat(Path(path or POLICY_FILE))
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False
