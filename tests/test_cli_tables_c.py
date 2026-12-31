"""CLI output, slice C (llm, mcp, net, notify, dns-lists, packages, policy, presets, prompts, publish-logins, rules,
schedule, secret-guard, secrets, service): lists are tables with a header, one item's fields aligned, state words in
their one colour - through the real entry point, colour forced on and off (user 2026-12-30)."""
import pytest

from cli_render_helpers import assert_aligned, cli, fake_env, plain


@pytest.fixture
def env(tmp_path):
    return fake_env(tmp_path)


def joined(lines):
    """Wrapped lines as one text (the wrapped rest of a last column joined to its start)."""
    return " ".join(plain(line).strip() for line in lines)


def fits(lines, columns=100):
    """Every line within the terminal's COLUMNS - textout.table()'s wrapped rest of a last column is indented 2 more
    than the column, so it may reach 2 past it (textout.table is shared: reported, not changed here)."""
    return all(len(plain(line)) <= columns + (2 if line.startswith(" ") else 0) for line in lines)


def lines_of(done):
    assert done.returncode == 0, done.stderr
    return [line for line in done.stdout.splitlines() if line.strip()]


# --- publish-logins ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_publish_logins_list_check_and_kinds_are_tables(env, colour):
    cli(env, "secrets", "set", "PYPI_TOKEN", stdin="pypi-x\n")
    assert cli(env, "publish-logins", "add", "pypi", "--secret", "PYPI_TOKEN").returncode == 0
    assert cli(env, "publish-logins", "add", "github", "--secret", "A_VERY_LONG_SECRET_NAME").returncode == 0
    listed = lines_of(cli(env, "publish-logins", "list", colour=colour))
    assert plain(listed[0]).split() == ["KIND", "HOSTS", "SECRET"]
    assert_aligned(listed, ["KIND", "HOSTS", "SECRET"])
    assert "pypi" in plain(listed[1]) and "PYPI_TOKEN" in plain(listed[1])
    assert "api.github.com, uploads.github.com" in plain(listed[2])
    checked = cli(env, "publish-logins", "check", colour=colour)
    assert checked.returncode == 1  # a secret is missing
    rows = [line for line in checked.stdout.splitlines() if line.strip()]
    assert plain(rows[0]).split() == ["KIND", "SECRET", "STATE"]
    assert_aligned(rows[:3], ["KIND", "SECRET", "STATE"])
    assert plain(rows[3]) == "keep it with: sandbox-ai secrets set A_VERY_LONG_SECRET_NAME"
    assert plain(rows[1]).split() == ["pypi", "PYPI_TOKEN", "ok"]
    assert plain(rows[2]).split() == ["github", "A_VERY_LONG_SECRET_NAME", "missing"]
    assert ("\033[" in checked.stdout) is colour
    if colour:
        assert "\033[32mok\033[0m" in checked.stdout and "\033[31mmissing\033[0m" in checked.stdout
    kinds = lines_of(cli(env, "publish-logins", "kinds", colour=colour))
    assert plain(kinds[0]).split() == ["KIND", "HOSTS", "WHAT"]
    assert_aligned(kinds, ["KIND", "HOSTS", "WHAT"])
    assert "variables NPM_TOKEN" in joined(kinds[1:3])
    assert fits(kinds)


def test_publish_logins_empty_list_and_check_say_so(env):
    assert "no publish logins" in cli(env, "publish-logins", "list").stdout
    done = cli(env, "publish-logins", "check")
    assert done.returncode == 0 and "no publish logins" in done.stdout


# --- notify --------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_notify_list_and_events_are_tables(env, colour):
    assert cli(env, "notify", "add", "phone", "--ntfy", "https://ntfy.sh/A-LONG-RANDOM-TOPIC-123").returncode == 0
    assert cli(env, "notify", "add", "hook-with-a-long-name", "--webhook", "https://hooks.example.org/x").returncode == 0
    listed = lines_of(cli(env, "notify", "list", colour=colour))
    names = ["NAME", "KIND", "EVENTS", "WHEN", "LAST SENT", "WHERE"]
    assert plain(listed[0]).startswith("NAME") and all(name in plain(listed[0]) for name in names)
    assert_aligned(listed, names)
    assert plain(listed[1]).split()[:5] == ["phone", "ntfy", "questions,alarms", "away", "-"]
    # (an address longer than its column's room is cut at its end, its settings after it: the table fits the
    # terminal - cli review R2 2026-12-30; --json has it whole)
    shown = joined(listed[1:3])
    assert "https://ntfy.sh/A-LONG-RANDOM" in shown and "(detail normal, rate 60 s)" in shown
    assert fits(listed) and "A-LONG-RANDOM-TOPIC-123" in cli(env, "notify", "list", "--json").stdout
    assert plain(listed[3]).startswith("hook-with-a-long-name")
    assert ("\033[" in "\n".join(listed)) is colour
    events = lines_of(cli(env, "notify", "events", colour=colour))
    assert plain(events[0]).split() == ["EVENT", "DEFAULT", "WHAT"]
    assert_aligned(events, ["EVENT", "DEFAULT", "WHAT"])
    assert plain(events[1]).split()[:2] == ["questions", "yes"] and fits(events)


# --- llm -----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_llm_list_show_providers_params_and_profiles_are_laid_out(env, colour):
    for name, kind, url in (("box", "ollama", "http://nas:11434"), ("lm", "lmstudio", "http://127.0.0.1:1234")):
        assert cli(env, "llm", "add", name, "--kind", kind, "--url", url, "--model", "qwen3-coder-next").returncode == 0
    listed = lines_of(cli(env, "llm", "list", colour=colour))
    names = ["NAME", "KIND", "URL", "KEY", "MODEL", "AGENTS"]
    assert plain(listed[0]).split() == names
    assert_aligned(listed, names)
    assert plain(listed[1]).split() == ["box", "ollama", "http://nas:11434", "-", "qwen3-coder-next", "all", "15"]
    shown = lines_of(cli(env, "llm", "show", "lm", colour=colour))
    assert plain(shown[0]) == "lm: LM Studio at http://127.0.0.1:1234"
    keyed = {plain(line).split("  ")[1]: plain(line) for line in shown[1:] if not plain(line).startswith("    ")}
    starts = {len(line) - len(line.split("  ", 2)[2].lstrip()) for line in keyed.values()}
    assert {"key", "agents", "loop guard", "default model"} <= set(keyed) and len(starts) == 1  # the values aligned
    assert fits(shown)
    providers = lines_of(cli(env, "llm", "providers", colour=colour))
    assert plain(providers[0]).split()[0] == "openrouter" and any(
        plain(line).startswith("  anthropic API  ") for line in providers)
    assert fits(providers)
    params = lines_of(cli(env, "llm", "params", "lm", colour=colour))
    assert plain(params[0]).split() == ["PARAMETER", "RANGE", "WHAT,", "AND", "WHERE", "IT", "IS", "SENT"]
    assert fits(params)
    profiles = lines_of(cli(env, "llm", "profiles", colour=colour))
    assert plain(profiles[0]).split() == ["PROFILE", "STATUS", "SETTINGS"]
    assert ("\033[" in "\n".join(listed + shown + profiles)) is colour
    assert fits(profiles)


# --- mcp, dns-lists, rules -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_mcp_catalog_and_show_are_a_table_and_aligned_fields(env, colour):
    catalog = lines_of(cli(env, "mcp", "catalog", colour=colour))
    assert plain(catalog[0]).split() == ["ENTRY", "NETWORK", "SIGNATURE", "WHAT"]
    assert_aligned(catalog, ["ENTRY", "NETWORK", "SIGNATURE", "WHAT"])
    at = next(index for index, line in enumerate(catalog) if plain(line).startswith("hub:crtsh "))
    assert plain(catalog[at]).split()[1:3] == ["allowlist", "signed"]
    assert "hosts crt.sh:443" in joined(catalog[at:at + 2])  # (its WHAT may wrap)
    assert ("\033[32msigned\033[0m" in catalog[1]) is colour and fits(catalog)
    shown = lines_of(cli(env, "mcp", "show", "demo", colour=colour))
    assert plain(shown[0]) == "demo: python3 -I /opt/sandbox-ai/mcp_demo.py (command, stopped)"
    assert plain(shown[1]).split()[0] == "limits" and plain(shown[2]).startswith("  log     ~/")  # (~: your HOME)


@pytest.mark.parametrize("colour", [False, True])
def test_dns_lists_status_is_a_grid(env, colour):
    lines = lines_of(cli(env, "dns-lists", "status", colour=colour))
    assert plain(lines[1]).split() == ["LIST", "CATEGORY", "ENTRIES", "AGE", "STATE"]
    assert plain(lines[2]).split()[0] == "sandbox-ai-telemetry" and plain(lines[2]).split()[-1] == "ok"
    assert ("\033[32mok\033[0m" in lines[2]) is colour


@pytest.mark.parametrize("colour", [False, True])
def test_rules_show_builtin_and_check_say_rules_in_words(env, colour):
    shown = lines_of(cli(env, "rules", "show", colour=colour))
    text = "\n".join(plain(line) for line in shown)
    assert '{"' not in text and "['" not in text  # no JSON or Python reprs
    header = next(line for line in shown if plain(line).split() == ["KIND", "RULE", "DECISION", "MATCHES"])
    row = shown[shown.index(header) + 1]
    assert plain(row).split()[:3] == ["http", "telemetry-claude-1", "deny"] and "host api.anthropic.com;" in plain(row)
    assert ("\033[31mdeny\033[0m" in row) is colour and fits(shown)
    builtin = lines_of(cli(env, "rules", "builtin", colour=colour))
    assert plain(builtin[0]).startswith("builtin:destructive  0 HTTP, 0 MCP, 8 tool, 0 device rules")
    assert fits(builtin)
    env_dir = env["XDG_CONFIG_HOME"] + "/sandbox-ai"
    import json
    import os
    os.makedirs(env_dir, exist_ok=True)
    with open(env_dir + "/rules.json", "w") as stream:
        json.dump({"version": 1, "http": [{"id": "gh", "host": "api.github.com", "methods": ["GET"], "path": "/**",
                                           "decision": "allow"}]}, stream)
    checked = lines_of(cli(env, "rules", "check", colour=colour))
    assert plain(checked[0]).split() == ["STATE", "RULESET", "SUMMARY"]
    assert plain(checked[1]).split()[:2] == ["ok", "rules.json"] and "(~/config/sandbox-ai/rules.json)" in plain(
        checked[1] + checked[-1]).replace(" ", "")


# --- presets, secret-guard, schedule, service, policy --------------------------------------------------------------

@pytest.mark.parametrize("colour", [False, True])
def test_presets_list_categories_dirs_and_show_are_laid_out(env, colour):
    listed = lines_of(cli(env, "presets", "list", colour=colour))
    assert plain(listed[0]) == "Development (development):" and plain(listed[1]).split() == ["PRESET", "TITLE"]
    assert_aligned(listed[1:4], ["PRESET", "TITLE"])
    categories = lines_of(cli(env, "presets", "categories", colour=colour))
    assert plain(categories[0]).split() == ["CATEGORY", "TITLE", "WHAT"] and fits(categories)
    dirs = lines_of(cli(env, "presets", "dirs", colour=colour))
    assert plain(dirs[0]).split() == ["ORDER", "STATE", "PRESETS", "DIRECTORY", "NOTE"]
    assert plain(dirs[1]).split()[:4] == ["yours", "used", "-", "~/config/sandbox-ai/presets"]
    shown = lines_of(cli(env, "presets", "show", "python", colour=colour))
    assert plain(shown[0]) == "python: Python  (Development, built-in)" and fits(shown)
    assert any(plain(line).startswith("  agents     claude, codex") for line in shown)
    assert ("\033[" in "\n".join(listed + dirs + shown)) is colour


@pytest.mark.parametrize("colour", [False, True])
def test_secret_guard_status_and_schedule_are_tables(env, colour):
    status = lines_of(cli(env, "secret-guard", "status", colour=colour))
    assert any(plain(line).split() == ["SHAPE", "WHAT", "ITS", "OWN", "SERVICE"] for line in status) and fits(status)
    assert any(plain(line).split()[:3] == ["github-token", "GitHub", "token"] for line in status)
    done = cli(env, "schedule", "add", "nightly", "--every", "1d", "--prompt", "review the code", "--", "claude")
    assert done.returncode == 0, done.stderr
    listed = lines_of(cli(env, "schedule", "list", colour=colour))
    assert plain(listed[0]).split() == ["NAME", "WHEN", "AGENT", "ASK", "NEXT", "LAST", "STATE"]
    assert plain(listed[1]).split()[-1] == "active" and ("\033[32mactive\033[0m" in listed[1]) is colour
    shown = lines_of(cli(env, "schedule", "show", "nightly", colour=colour))
    assert fits(shown) and any(plain(line) == "Workspace    ~" for line in shown)


def test_service_files_are_a_grid_with_sizes_and_local_times(monkeypatch, capsys):
    import importlib.util
    from cli_render_helpers import ROOT
    spec = importlib.util.spec_from_file_location("service_live_tables_c", ROOT / "sandbox/service_live.py")
    sl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sl)
    rows = [{"modified": "2026-12-30T14:05:09Z", "size": 104, "name": "pcap-20261230-140500/capture.pcap0",
             "path": "/x/pcap-20261230-140500/capture.pcap0"},
            {"modified": "2026-12-30T13:00:00Z", "size": 5 * 1024 ** 2, "name": "pcap-20261230-130000/b.pcap",
             "path": "/x/pcap-20261230-130000/b.pcap"}]
    monkeypatch.setattr(sl, "file_rows", lambda start: ({"name": "web"}, rows))
    monkeypatch.setenv("NO_COLOR", "1")
    sl.files("web")
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == ["MODIFIED", "SIZE", "FILE"]
    assert lines[1].split()[2:] == ["104", "B", "pcap-20261230-140500/capture.pcap0"]
    assert lines[2].split()[2:] == ["5.0", "MiB", "pcap-20261230-130000/b.pcap"]
    assert lines[1].index("B ") == lines[2].index("B ")  # sizes right-aligned


def test_policy_show_says_each_key_in_words(monkeypatch):
    import importlib.util
    from cli_render_helpers import ROOT
    spec = importlib.util.spec_from_file_location("policy_cmd_tables_c", ROOT / "sandbox/policy_cmd.py")
    pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pc)

    class Launcher:
        POLICY_FILE = "/etc/sandbox-ai/policy.json"

        def load_policy(self):
            return {"version": 1, "forbid": ["--vpn", "--allow-all"], "ask": {"push": "ask"}, "telemetry_off": True}
    monkeypatch.setattr(pc, "launcher", lambda: Launcher())
    monkeypatch.setenv("NO_COLOR", "1")
    lines = []
    assert pc.main(["show"], out=lines.append) == 0
    assert lines == ["policy /etc/sandbox-ai/policy.json:", "  ask            push=ask",
                     "  forbid         --vpn, --allow-all", "  telemetry_off  yes", "  version        1"]


@pytest.mark.parametrize("colour", [False, True])
def test_mcp_list_and_dns_lists_catalog_are_tables_that_fit(env, colour):
    listed = lines_of(cli(env, "mcp", "list", colour=colour))
    names = ["NAME", "STATUS", "LIMITS", "SERVES", "CATALOG", "COMMAND"]
    assert plain(listed[0]).split() == names and plain(listed[1]).split()[:2] == ["demo", "stopped"]
    assert_aligned(listed, names) and fits(listed)
    assert ("\033[90mstopped\033[0m" in listed[1]) is colour
    catalog = lines_of(cli(env, "dns-lists", "catalog", colour=colour))
    header = next(line for line in catalog if plain(line).split() == ["ID", "SOURCE", "LIST"])
    row = catalog[catalog.index(header) + 1]
    assert plain(row).split()[:3] == ["[", "]", "hagezi-light"] and "; licence GPL-3.0" in plain(row)
    assert fits(catalog)
    tools = lines_of(cli(env, "mcp", "tools", colour=colour))
    assert fits(tools) and plain(tools[0]).startswith("No MCP tool definitions pinned for ")
