"""ARTEX's documentation (review round 4 of 0.2.84): how a pentester gets the findings out today, what macOS changes
for ARTEX, what a restart does to the console's login, and how kept data is restored into another session."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def text(name):
    return " ".join((ROOT / name).read_text().split())


GUIDES = ("docs/guide/start.md", "docs/guide/de/start.md")


def test_4_the_findings_are_exported_by_the_console_and_by_its_api():
    """Finding 4: nothing said how to get the findings out. The console's export, the API's export (the formats of
    server/server.go at the reviewed commit: md-single, md-zip, csv, json; scope all|filtered|selected) and ARTEX's
    whole backup (GET /api/system/backup/export, restored by POST /api/system/backup/restore)."""
    for name in ("docs/ARTEX.md", *GUIDES):
        said = text(name)
        assert "/api/exploration/findings/export?scope=all&format=md-single" in said, name
        assert "md-zip" in said and "/api/system/backup/export" in said, name
    said = text("docs/ARTEX.md")
    assert "## Getting its findings out" in (ROOT / "docs/ARTEX.md").read_text()
    for word in ("csv", "json", "/api/system/backup/restore", "Authorization: Bearer"):
        assert word in said, word


def test_9_a_restart_never_claims_the_console_s_login_holds():
    """Finding 9: the guide said a restart keeps the console's login; ARTEX's token key is new at every start."""
    for name in GUIDES:
        said = text(name)
        assert "login holds" not in said and "Anmeldung hält" not in said and "Anmeldung bleibt" not in said, name
    assert "log in again" in text("docs/guide/start.md")
    assert "melden Sie sich neu an" in text("docs/guide/de/start.md")


def test_8_macos_names_artex_s_volume_in_the_vm_its_memory_and_its_build():
    """Finding 8: on a Mac ARTEX's volume is in podman machine's VM (rm or reset deletes the findings), it needs
    4 GB on top of the agent, its build about 5 GB; ARTEX.md said it "works the same" there."""
    for name in ("docs/guide/troubleshooting.md", "docs/guide/de/troubleshooting.md"):
        said = text(name)
        limits = said[said.index("macOS"):]
        assert "--artex" in limits and "podman machine rm" in limits and "podman machine reset" in limits, name
        assert "4 GB" in limits and "5 GB" in limits, name
    said = text("docs/ARTEX.md")
    assert "works the same with podman machine" not in said
    assert "podman machine reset" in said


def test_s2_kept_data_is_restored_into_an_emptied_volume_or_by_artex_s_own_backup():
    """Suspicion S2 (real): `podman volume import` extracts over what is there - into a session's volume that its
    first start initialised, PostgreSQL's files of both clusters mix. Docs and the copy's words say to empty it first,
    or to use ARTEX's own backup."""
    said = text("docs/ARTEX.md")
    assert "/v -mindepth 1 -delete" in said and "/api/system/backup/restore" in said
    source = (ROOT / "sandbox/sessions_03_stop_delete_list_transfer_cli.py").read_text()
    assert "/v -mindepth 1 -delete" in source
    assert re.search(r"empty", source[source.index("def artex_left_behind"):][:2500])
    assert '"localhost/sandbox-ai-artex:latest /v -mindepth 1 -delete")' in source and \
        'IMAGE = "localhost/sandbox-ai-artex:latest"' in (ROOT / "sandbox/artex.py").read_text(), "ARTEX's image"
    for name in GUIDES:
        assert "-mindepth" not in text(name) and ("empty" in text(name) or "leeren" in text(name)), name


def test_11_the_command_list_names_artex_data_and_the_readme_names_artex():
    """Finding 11: install.md's list of commands had `artex console` only; the README's points named no ARTEX."""
    for name in ("docs/guide/install.md", "docs/guide/de/install.md"):
        assert "`sandbox-ai artex data list\\|delete" in (ROOT / name).read_text(), name
    for name in ("README.md", "README_DE.md"):
        assert "ARTEX" in text(name), name


def test_11_the_preset_tells_the_agent_that_artex_s_api_needs_the_console_s_login():
    """Finding 11: the artex-pentest preset gave the agent ARTEX's API address; the agent has no password for it."""
    import json
    prompt = json.loads((ROOT / "sandbox/presets/artex-pentest.json").read_text())["prompt"]
    assert "login" in prompt and "only the human has" in prompt, prompt


def test_preset_choice_may_carry_options():
    """A preset's choice may bring "options" (fix/artex-r2tls: only --pentest-scope, --pentest-rate, --pentest-window,
    as artex-pentest's mode=all does): the guide's choice format says so, in both languages."""
    for name in GUIDES:
        said = text(name)
        line = said[said.index('"choices": {"fine-grained"'):][:1200]
        assert '"options"' in line, name
        for option in ("--pentest-scope", "--pentest-rate", "--pentest-window"):
            assert option in line, (name, option)
