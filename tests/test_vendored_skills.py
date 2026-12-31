"""The third-party skills sandbox-ai ships as built-in kits (hallmark, superpowers, playwright-skill, hyperframes,
security-audit, design-system, ffuf, tdd, bughunter, cloudflare, trailofbits, specterops, osint, elevenlabs; hallmark-hook for hallmark's edit-time lint hook): vendored, reviewed
(docs/skills-review.md), pinned to an upstream commit at least 14 days old, the same files for Claude Code, Codex
and OpenCode, off unless a start names the kit, their hooks off until approved, their telemetry off, and nothing
fetched at run time.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("sandbox_for_vendored_skills", "sandbox/agent_sandbox.py")
k = load("kits_for_vendored_skills", "sandbox/kits.py")
kitctl = load("kitctl_for_vendored_skills", "sandbox/kitctl.py")
AGENTS = ("claude", "codex", "opencode", "opencode2", "hermes", "dsh", "qwen", "goose", "openhands", "nanobot", "letta", "pi", "omp", "vibe", "zcode")
# The latest commit date a pin may have: 14 days before the release that brought these kits (0.1.94, 2026-11-12).
NEWEST_PIN = "2026-10-29"
# bughunter came with 0.2.54 (2026-11-30): its pin is the newest commit at least 14 days old (2026-11-16).
# cloudflare came with 0.2.83 (2026-12-16): its pin (2026-11-24) was the newest eligible when it was chosen; two commits of
# 2026-12-02 were not taken (docs/skills-review.md, cloudflare), so the limit here is the pinned commit's own date.
CLOUDFLARE_SKILLS = [
    "agents-sdk", "artifacts", "basin", "cf-cli", "cloudflare", "cloudflare-app-bootstrap",
    "cloudflare-email-service", "cloudflare-one", "cloudflare-one-migrations", "durable-objects", "flagship",
    "frameworks-on-cloudflare", "gateway-workers", "k2", "nextjs-on-cloudflare", "sandbox-migrate-to-next",
    "sandbox-next", "sandbox-stable", "turnstile-spin", "web-perf", "workers-best-practices",
    "workers-development", "workers-profiling", "wrangler"]
# trailofbits came with 0.2.83 (2026-12-16): its pin is the newest first-parent commit at least 14 days old (2026-11-12).
# specterops came with 0.2.83 (2026-12-16): its pin is the newest first-parent commit at least 14 days old (2026-12-02).
PIN_LIMIT = {"bughunter": "2026-11-16", "cloudflare": "2026-11-24", "osint": "2026-12-02", "specterops": "2026-12-02",
             "trailofbits": "2026-11-12"}

SPECTEROPS_SKILLS = [
    "beacon-object-file-development", "binary-ninja-mcp-analysis", "c2-bof-development",
    "cobalt-strike-beacon-interpreter",
    "cobalt-strike-ops", "code-review", "codex-activity-report",
    "com-proxy-triage", "cpp-core-guidelines", "cwe-code-review",
    "electron-app-audit", "electron-candidate-discovery", "electron-install-persistence",
    "electron-squirrel-repackage", "finding-report", "ghidra-mcp-analysis", "ghostwriter-mcp", "ghostwriter-oplog",
    "git-cleanup", "git-merge", "git-preflight", "iac-attack-surface", "linux-process-injection",
    "ludus-development", "macos-initial-access", "mythic-implant-development", "mythic-profiles",
    "mythic-translation-containers", "nftables-allow-source", "nmap-parse", "oc2-bof-script-development",
    "oc2-bot-development", "oc2-ops", "openhound-development", "openssf-python-review", "opentelemetry-codex",
    "osint-recon", "owasp-security-code-review", "proxychains-tunnel", "readme-generation", "scaffold-python",
    "scaffold-security", "sccm-recon", "sccm-takeover-relay", "sccmhunter-install-local", "secret-scan",
    "security-review", "shodan", "source-research", "ssh-ops", "timeline-asciinema", "timeline-cobaltstrike",
    "timeline-consolidator", "timeline-ghostwriter", "timeline-markdown-notes", "timeline-mythic",
    "timeline-pdf-notes", "timeline-workflow", "webapp-qa", "webapp-review"]
# osint came with 0.2.83 (2026-12-16): its pin is at least 14 days old (2026-12-02 or older).

BUGHUNTER_SKILLS = [
    "apk-redteam-pipeline", "bb-local-toolkit", "bb-methodology", "bug-bounty", "bugcrowd-reporting",
    "cloud-iam-deep", "enterprise-vpn-attack", "evidence-hygiene", "hunt-api-misconfig", "hunt-aspnet",
    "hunt-ato", "hunt-auth-bypass", "hunt-brute-force", "hunt-business-logic", "hunt-cache-poison",
    "hunt-captcha-bypass", "hunt-cicd", "hunt-clickjacking", "hunt-cloud-misconfig", "hunt-cors",
    "hunt-csrf", "hunt-deserialization", "hunt-dispatch", "hunt-dom", "hunt-exceptional-conditions",
    "hunt-file-upload", "hunt-fintech-graphql", "hunt-forgot-password", "hunt-graphql", "hunt-grpc",
    "hunt-host-header", "hunt-html-injection", "hunt-http-smuggling", "hunt-idor", "hunt-jwt-crypto",
    "hunt-k8s", "hunt-laravel", "hunt-ldap", "hunt-lfi", "hunt-llm-ai", "hunt-mfa-bypass", "hunt-misc",
    "hunt-nextjs", "hunt-nodejs", "hunt-nosqli", "hunt-ntlm-info", "hunt-oauth", "hunt-open-redirect",
    "hunt-race-condition", "hunt-rag-vector", "hunt-rce", "hunt-saml", "hunt-session", "hunt-shadow-api",
    "hunt-sharepoint", "hunt-source-leak", "hunt-spa-api", "hunt-springboot", "hunt-sqli", "hunt-ssrf",
    "hunt-ssti", "hunt-subdomain", "hunt-tls-network", "hunt-websocket", "hunt-xss", "hunt-xxe",
    "ios-redteam-pipeline", "m365-entra-attack", "meme-coin-audit", "mid-engagement-ir-detection",
    "offensive-osint", "okta-attack", "osint-methodology", "recon-scope-triage", "redteam-mindset",
    "redteam-report-template", "report-writing", "security-arsenal", "supply-chain-attack-recon",
    "triage-validation", "vmware-vcenter-attack", "web2-recon", "web3-audit"]

TRAILOFBITS_SKILLS = [
    "address-sanitizer", "aflpp", "agentic-actions-auditor", "algorand-vulnerability-scanner", "atheris",
    "audit-augmentation", "audit-context-building", "audit-prep-assistant", "burpsuite-project-parser",
    "cairo-vulnerability-scanner", "cargo-fuzz", "code-maturity-assessor",
    "codeql", "constant-time-analysis", "constant-time-testing", "cosmos-vulnerability-scanner",
    "coverage-analysis", "crypto-protocol-diagram", "cvss-scoring", "devcontainer-setup",
    "diagramming-code", "differential-review", "dwarf-expert", "entry-point-analyzer",
    "firebase-apk-scanner", "fp-check", "fuzzing-dictionary", "fuzzing-obstacles", "genotoxic", "gh-cli",
    "github-triage", "goal-prompt", "graph-evolution", "guidelines-advisor", "harness-writing",
    "interpreting-culture-index", "let-fate-decide", "libafl", "libfuzzer", "mermaid-to-proverif",
    "modern-cpp", "modern-python", "mutation-testing", "open-sourcing", "ossfuzz", "post-patch-validation",
    "property-based-testing", "review-walkthrough", "ruzzy", "sarif-parsing", "second-opinion",
    "secure-workflow-guide", "semgrep", "semgrep-rule-creator", "semgrep-rule-variant-creator",
    "sharp-edges", "slicing-code-context", "solana-vulnerability-scanner", "spec-to-code-compliance",
    "substrate-vulnerability-scanner", "taint-trace",
    "testing-handbook-generator", "token-integration-analyzer", "ton-vulnerability-scanner", "trailmark",
    "trailmark-finding-triage", "trailmark-review-gate", "trailmark-structural", "trailmark-summary",
    "trailmark-variant-neighborhood", "variant-analysis", "vector-forge", "vulnerability-triage-brocards",
    "writing-lean-proofs", "wycheproof"]
# osint (Claude-OSINT): of its 9 skills seven ship (six have a description over 1024 characters, which the staged copy
# gets shortened for the agents that have the limit; bughunter ships its own osint-methodology and offensive-osint);
# docs/skills-review.md.
OSINT_LONG = ["cloud-saas-exposure", "continuous-exposure-monitoring", "email-domain-security",
              "exposure-risk-quantification", "identity-provider-recon", "org-attack-surface"]
OSINT_SKILLS = sorted(["osint-autopilot", *OSINT_LONG])
OSINT_LEFT_OUT_NAMES = ["offensive-osint", "osint-methodology"]
# elevenlabs came with 0.2.90 (2026-12-28): its pin is the newest first-parent commit at least 14 days old (2026-12-08;
# the next one, 2026-12-15, was 13 days old).
PIN_LIMIT["elevenlabs"] = "2026-12-14"
ELEVENLABS_SKILLS = ["agents", "dubbing", "migration", "music", "onboarding", "realtime", "setup-api-key",
                     "sound-effects", "speech-engine", "speech-to-text", "text-to-speech", "voice-changer",
                     "voice-isolator"]

# kit -> (upstream repository, pinned commit, the skills it brings)
VENDORED = {
    "hallmark": ("https://github.com/Nutlope/hallmark", "8f6969f8922caabde9de1784959eae11ddf68073", ["hallmark"]),
    "superpowers": ("https://github.com/obra/superpowers", "2ce8aa15d05bd57213e6f746f953aafb7ded7a8b",
                    ["brainstorming", "dispatching-parallel-agents", "executing-plans",
                     "finishing-a-development-branch", "receiving-code-review", "requesting-code-review",
                     "subagent-driven-development", "systematic-debugging", "test-driven-development",
                     "using-git-worktrees", "using-superpowers", "verification-before-completion", "writing-plans",
                     "writing-skills"]),
    "playwright-skill": ("https://github.com/lackeyjb/playwright-skill", "dd47a6a023e249eb1b36e9e943eab89d0900865d",
                         ["playwright-skill"]),
    "hyperframes": ("https://github.com/heygen-com/hyperframes", "cfa653af4d0f95d751286fb25c8d38bdb56ef663",
                    ["figma", "hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use",
                     "remotion-to-hyperframes", "slideshow"]),
    "security-audit": ("https://github.com/cloudflare/security-audit-skill",
                       "c1c8a8c1471069fb0e188eeaff69b8e8db6564a8", ["security-audit"]),
    "design-system": ("https://github.com/anthropics/knowledge-work-plugins",
                      "2574e29377c7173d0cecffef29a6ecbd7f8ccb5d", ["design-system"]),
    "ffuf": ("https://github.com/jthack/ffuf_claude_skill", "50fd4af4d8bd60cfc48fd84eda1720fbd718857d",
             ["ffuf-web-fuzzing"]),
    "tdd": ("https://github.com/mattpocock/skills", "59db609eb1e18aaf59b63284d0e52255aff0c63c", ["tdd"]),
    "bughunter": ("https://github.com/elementalsouls/Claude-BugHunter", "64410edb7f445e1837665e2fd713d47958a51094",
                  BUGHUNTER_SKILLS),
    "cloudflare": ("https://github.com/cloudflare/skills", "ff191de7d903788eceaf516a514ae7d3b56b924a",
                   CLOUDFLARE_SKILLS),
    "trailofbits": ("https://github.com/trailofbits/skills", "149d7b21f4067765b82e67029730b42d228ef4b4",
                    TRAILOFBITS_SKILLS),
    "specterops": ("https://github.com/SpecterOps/skills", "8d7ba514c342758b0c31878080be73a431d5e678",
                   SPECTEROPS_SKILLS),
    "osint": ("https://github.com/elementalsouls/Claude-OSINT", "c359ec1b44d01d324ba98698277e96ccbcd3e890",
              OSINT_SKILLS),
    "elevenlabs": ("https://github.com/elevenlabs/skills", "19f67eb4da5a6f66466f2f57baf01909d137241f",
                   ELEVENLABS_SKILLS),
}
# Files of sandbox-ai's own in a vendored kit (kit.json lists every upstream file).
OWN = {"kit.json", "README.md", "NOTICE"}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    home = tmp_path / "host"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "CODEX_HOME",
                 "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    return home


def args(tmp_path, agent="claude", *options):
    a = s.parse_args([agent, "--workspace", str(tmp_path / "work"), "--no-auth", *options])
    s.validate(a)
    return a


def provenance(kit):
    return json.loads((k.BUILTIN_KITS / kit / "kit.json").read_text())


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def front_matter(path):
    """The top-level keys of a SKILL.md's front matter as text: plain, quoted, folded (`>`, `>-`) and literal (`|`)
    scalars alike, so a description's length is the real one (a one-line regex saw `>-`, two characters)."""
    text = path.read_text()
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, f"{path}: no front matter"
    lines = match.group(1).split("\n")
    meta = {}
    i = 0
    while i < len(lines):
        found = re.match(r"([A-Za-z][\w-]*):(.*)$", lines[i])
        i += 1
        if not found:
            continue
        key, value = found.group(1), found.group(2).strip()
        rest = []
        while i < len(lines) and (not lines[i].strip() or lines[i][0] in " \t"):
            rest.append(lines[i].strip())
            i += 1
        while rest and not rest[-1]:
            rest.pop()
        block = re.fullmatch(r"([>|])[+-]?\d*", value)
        if block and block.group(1) == "|":
            value = "\n".join(rest)
        elif block:  # folded: lines joined by a space, a blank line is a line break
            value = re.sub(r" ?\n ?", "\n", " ".join(part if part else "\n" for part in rest)).strip()
        else:
            value = " ".join([value, *[part for part in rest if part]]).strip().strip("\"'")
        meta[key] = value
    return meta


def test_front_matter_reads_folded_and_literal_descriptions_in_full(tmp_path):
    """A `>-` or `|` description is measured by its text, not by the indicator (nine trailofbits skills use `>-`)."""
    def meta(body):
        path = tmp_path / "SKILL.md"
        path.write_text(f"---\n{body}\n---\nbody\n")
        return front_matter(path)
    assert meta("name: a\ndescription: plain one") == {"name": "a", "description": "plain one"}
    assert meta('name: a\ndescription: "quoted"')["description"] == "quoted"
    assert meta("name: a\ndescription: >-\n  first line\n  second line\nlicense: MIT")["description"] == \
        "first line second line"
    assert meta("name: a\ndescription: >\n  folded\n  text\n")["description"] == "folded text"
    assert meta("name: a\ndescription: |\n  literal\n  text\nmetadata:\n  author: x")["description"] == "literal\ntext"
    assert meta("name: a\ndescription: plain\n  continued here")["description"] == "plain continued here"
    assert "author" not in meta("name: a\ndescription: d\nmetadata:\n  author: x")
    long = meta("name: a\ndescription: >-\n" + "".join("  " + "word " * 10 + "\n" for _ in range(30)))["description"]
    assert len(long) > 1000


# --- provenance: pinned, unchanged, licensed --------------------------------------------------------------------

@pytest.mark.parametrize("kit", sorted(VENDORED))
def test_the_vendored_files_are_exactly_the_pinned_upstream_files(kit):
    """kit.json names the repository and the full commit; every file it lists is there with its SHA-256 and the
    git blob id of the upstream file at that commit (so `git ls-tree -r COMMIT` upstream proves it unchanged), and
    the kit holds nothing else but sandbox-ai's own README, NOTICE, kit.json and the agents' markers."""
    repository, commit, skills = VENDORED[kit]
    document = provenance(kit)
    assert document["upstream"]["repository"] == repository and document["upstream"]["commit"] == commit
    assert re.fullmatch(r"[0-9a-f]{40}", commit)
    assert document["upstream"]["committed"][:10] <= PIN_LIMIT.get(kit, NEWEST_PIN), "pins are at least 14 days old"
    assert sorted(document["skills"]) == sorted(skills)
    # superpowers, security-audit and hallmark: in every start (kits.default_kits; the user's decision, 2026-12-03)
    on = kit in ("superpowers", "security-audit", "hallmark")
    assert document["agents"] == list(AGENTS) and document["default"] == ("on" if on else "off")
    root = k.BUILTIN_KITS / kit
    present = set()
    for path in root.rglob("*"):
        if path.is_file():
            present.add(path.relative_to(root).as_posix())
        assert not path.is_symlink(), path
    listed = set(document["files"])
    markers = {f"{agent}/{k.SHARED_SKILLS_MARKER}" for agent in AGENTS}
    assert present == listed | OWN | markers, present ^ (listed | OWN | markers)
    for relative, entry in document["files"].items():
        data = (root / relative).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], relative
        assert blob_id(data) == entry["blob"], relative
        assert bool((root / relative).stat().st_mode & 0o111) == (entry["mode"] == "100755"), relative


@pytest.mark.parametrize("kit", sorted(VENDORED))
def test_every_vendored_kit_keeps_the_upstream_licence_and_a_notice(kit):
    root = k.BUILTIN_KITS / kit
    document = provenance(kit)
    notice = (root / "NOTICE").read_text()
    assert document["upstream"]["repository"] in notice and document["upstream"]["commit"] in notice
    assert "docs/skills-review.md" in notice
    if kit == "ffuf":
        # Upstream states MIT in its README and ships no licence file: the README is kept as the evidence.
        assert "MIT License" in (root / "UPSTREAM-README.md").read_text()
        assert "no LICENSE file" in notice and "MIT" in document["upstream"]["license"]
    else:
        assert "LICENSE" in document["files"] and document["files"]["LICENSE"]["upstream"] == "LICENSE"
        text = (root / "LICENSE").read_text()
        assert ("Apache License" in text) == (document["upstream"]["license"] == "Apache-2.0")
    assert (root / "README.md").read_text().strip(), "the first line describes the kit (kits list, the app)"


def test_the_pins_are_the_ones_the_review_names():
    review = (ROOT / "docs/skills-review.md").read_text()
    for kit, (repository, commit, _) in VENDORED.items():
        assert commit in review and repository in review, kit
    for heading in ("## hallmark", "## superpowers", "## playwright-skill", "## claude-d3js-skill", "## hyperframes",
                    "## security-audit", "## design-system", "## ffuf", "## tdd", "## bughunter", "## cloudflare", "## trailofbits", "## specterops", "## osint", "## elevenlabs"):
        assert heading in review, heading


def test_the_unlicensed_d3js_skill_is_not_vendored():
    """chrisvoncsefalvay/claude-d3js-skill has no licence: nothing of it may be redistributed."""
    assert not (k.BUILTIN_KITS / "d3js").exists()
    assert not list(k.BUILTIN_KITS.glob("*/skills/d3-viz"))


@pytest.mark.parametrize("kit", sorted(VENDORED))
def test_every_skill_is_valid_for_claude_codex_and_opencode(kit, tmp_path):
    """Each skill folder has a SKILL.md whose name is the folder's (OpenCode requires it; ^[a-z0-9]+(-[a-z0-9]+)*$)
    and a description of 1 to 1024 characters (OpenCode's and Codex's limit) AS INSTALLED for an agent that has the
    limit (kits.stage shortens a longer one in the staged copy; the kit's file is upstream's, unchanged); no SKILL.md
    sits deeper (OpenCode would take it for another skill)."""
    for skill in VENDORED[kit][2]:
        folder = k.BUILTIN_KITS / kit / "skills" / skill
        meta = front_matter(folder / "SKILL.md")
        assert meta["name"] == skill and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", skill)
        assert len(meta["description"]) > 0
        installed = tmp_path / skill / "SKILL.md"
        installed.parent.mkdir()
        installed.write_bytes((folder / "SKILL.md").read_bytes())
        k.shorten_skill_description(installed)
        shown = front_matter(installed)
        assert shown["name"] == skill and 0 < len(shown["description"]) <= 1024, skill
        assert (len(shown["description"]) == len(meta["description"])) or len(meta["description"]) > 1024
        assert [p for p in folder.rglob("SKILL.md") if p.parent != folder] == []


# --- every agent sees them, only when the kit is named -----------------------------------------------------------

@pytest.mark.parametrize("agent", AGENTS)
@pytest.mark.parametrize("kit", sorted(VENDORED))
def test_the_kit_brings_its_skills_to_every_agent_in_a_dry_start(tmp_path, kit, agent):
    """--kit NAME: the dry run's kit plan lists the kit's skills for every agent, and a start stages them read-only
    where the agent looks: ~/.claude/skills (Claude Code), ~/.agents/skills (Codex), ~/.config/opencode/skills
    (OpenCode)."""
    a = args(tmp_path, agent, "--kit", kit)
    plan = s.kit_plan(a)
    assert {"kit": f"kit {kit}", "path": str(k.BUILTIN_KITS / kit / agent)} in plan["sources"]
    assert set(VENDORED[kit][2]) <= set(plan["entries"]["skills"])
    home, staging = tmp_path / "home", tmp_path / "staging"
    home.mkdir()
    mounts, notes, _ = s.prepare_kits(a, home, staging)
    skills_mount = next(source for source, target, mode in mounts
                        if target == f"/root/{k.LAYOUT[agent]['skills']}" and mode == "ro")
    for skill in VENDORED[kit][2]:
        staged = Path(skills_mount) / skill / "SKILL.md"
        source = k.BUILTIN_KITS / kit / "skills" / skill / "SKILL.md"
        if k.has_description_limit(agent) and len(front_matter(source)["description"]) > 1024:
            # a long description is cut in the staged copy only; the body is upstream's, byte for byte
            assert front_matter(staged)["description"] != front_matter(source)["description"]
            assert staged.read_bytes().split(b"\n---\n", 1)[1] == source.read_bytes().split(b"\n---\n", 1)[1]
        else:
            assert staged.read_bytes() == source.read_bytes()
    assert "sandbox-ai" in os.listdir(skills_mount)  # sandbox-ai's own skill stays
    assert not any("not used for" in note for note in notes), notes


@pytest.mark.parametrize("agent", AGENTS)
def test_no_vendored_skill_without_the_kit(tmp_path, agent):
    """Off by default, but for superpowers, security-audit and hallmark (in every start since 2026-12-03): a start
    that names no kit gets sandbox-ai's own skill, the default kit's and those three kits' skills."""
    skills = set(s.kit_plan(args(tmp_path, agent))["entries"].get("skills", []))
    for kit, (_, _, names) in VENDORED.items():
        if kit in ("superpowers", "security-audit", "hallmark"):
            assert set(names) <= skills, kit
        else:
            assert not skills & set(names), kit
    skills = set(s.kit_plan(args(tmp_path, agent, "--no-default-kit"))["entries"].get("skills", []))
    for kit, (_, _, names) in VENDORED.items():
        assert not skills & set(names), kit
    template = json.loads((k.TEMPLATES / "claude/marketplaces.json").read_text())
    assert not [p for p in template.get("plugins", []) if p.split("@")[0] in VENDORED]


def test_a_shared_skills_folder_counts_only_for_sandbox_ais_own_kits(tmp_path):
    """The marker gives a built-in kit's agent folder the kit's shared skills/; in a kit of the user's it means
    nothing (a user's kit holds its skills in each agent folder, as always)."""
    mine = tmp_path / "mine"
    (mine / "skills/sneaky").mkdir(parents=True)
    (mine / "skills/sneaky/SKILL.md").write_text("---\nname: sneaky\ndescription: x\n---\n")
    (mine / "claude").mkdir()
    (mine / "claude" / k.SHARED_SKILLS_MARKER).write_text("")
    assert k.shared_skills(mine / "claude") is None
    plan = k.scan("claude", [("kit-dir mine", mine / "claude")])
    assert "sneaky" not in plan["entries"]["skills"]
    assert k.shared_skills(k.BUILTIN_KITS / "tdd/codex") == k.BUILTIN_KITS / "tdd/skills"
    assert k.shared_skills(k.BUILTIN_KITS / "egm/claude") is None


def test_two_kits_with_the_same_skill_are_refused_and_the_tdd_skills_do_not_collide(tmp_path):
    """superpowers' test-driven-development and Matt Pocock's tdd are separate skills: both kits together work."""
    plan = s.kit_plan(args(tmp_path, "claude", "--kit", "superpowers", "--kit", "tdd"))
    assert {"test-driven-development", "tdd"} <= set(plan["entries"]["skills"])


def test_kits_list_shows_every_vendored_kit_with_its_skills_per_agent():
    inventory = kitctl.inventory()
    found = {kit["name"]: kit for kit in inventory["kits"] if kit["kind"] == "builtin"}
    for kit, (_, _, skills) in VENDORED.items():
        assert set(found[kit]["agents"]) == set(AGENTS), kit
        for agent in AGENTS:
            assert found[kit]["agents"][agent]["skills"] == sorted(skills), (kit, agent)
            assert found[kit]["agents"][agent]["error"] is None
        assert found[kit]["description"] and not found[kit]["editable"]
    assert set(found["hallmark-hook"]["agents"]) == {"claude"}
    assert set(found["egm"]["agents"]) == {"claude"}


# --- hooks off, nothing fetched ----------------------------------------------------------------------------------

def test_no_vendored_kit_has_hooks_and_hallmarks_hook_is_opt_in(tmp_path):
    """No vendored kit runs a hook. hallmark's edit-time lint hook is a kit of its own (hallmark-hook, Claude only):
    named at a start it still runs only after `sandbox-ai kits trust-hooks hallmark-hook`; its installer
    (install-hook.mjs, which rewrites a settings.json) is not vendored."""
    for kit in VENDORED:
        assert not list((k.BUILTIN_KITS / kit).glob("*/hooks")), kit
        assert not list((k.BUILTIN_KITS / kit).glob("**/hooks.json")), kit
    assert not (k.BUILTIN_KITS / "hallmark/skills/hallmark/scripts/install-hook.mjs").exists()
    assert (k.BUILTIN_KITS / "hallmark/skills/hallmark/scripts/lint-hook.mjs").is_file()
    a = args(tmp_path, "claude", "--kit", "hallmark", "--kit", "hallmark-hook")
    plan = s.kit_plan(a)
    hook = next(h for h in plan["hooks"] if h["kit"] == "kit hallmark-hook")
    assert hook["hooks"] == 1 and hook["errors"] == [] and hook["trusted"] is False
    info = k.read_hooks("claude", k.BUILTIN_KITS / "hallmark-hook/claude/hooks")
    assert [(h["event"], h["matcher"]) for h in info["hooks"]] == [("PostToolUse", "Write|Edit|MultiEdit")]
    assert "/root/.claude/skills/hallmark/scripts/lint-hook.mjs" in info["hooks"][0]["command"]
    # Not approved: the start installs no hook of it.
    home, staging = tmp_path / "home", tmp_path / "staging"
    home.mkdir()
    s.prepare_kits(a, home, staging)
    assert not [h for h in (a.kit_hooks or []) if "hallmark" in json.dumps(h, default=str)
                and h.get("trusted")]
    for agent in ("codex", "opencode"):
        with pytest.raises(ValueError, match="only for claude"):
            k.sources(s.parse_args([agent, "--kit", "hallmark-hook"]))


def test_the_vendored_kits_install_nothing_from_the_network(tmp_path):
    """No marketplace, no plugin, no npm plugin: the skills are copied from sandbox-ai's own files at a start."""
    for kit in VENDORED:
        assert not list((k.BUILTIN_KITS / kit).glob(f"*/{k.PLUGINS_FILE}")), kit
    for agent in AGENTS:
        a = args(tmp_path, agent, *[option for kit in VENDORED for option in ("--kit", kit)])
        plan = s.kit_plan(a)
        plugins = plan.get("plugins") or {}
        assert not [p for p in plugins.get("missing", []) + plugins.get("npm", []) if p.split("@")[0] in VENDORED]
        for label, path in k.sources(a):
            assert not str(path).startswith(("http:", "https:"))
    # No hyperframes plugin manifest two folders above its SKILL.md: its plugin launcher (which fetches the CLI
    # through npm) is never chosen; the skills run the hyperframes the image recipe installs.
    for name in ("plugin.json", ".claude-plugin", ".codex-plugin"):
        assert not (k.BUILTIN_KITS / "hyperframes" / name).exists()


def test_the_superpowers_plugin_is_pinned_to_a_commit_at_least_14_days_old():
    """The marketplace entry superpowers@sandbox-ai (for whoever wants the plugin with its SessionStart hook) is
    pinned to the commit the kit vendors, v7.0.1; v7.0.2 (2026-11-03) was younger than 14 days."""
    manifest = json.loads((k.MARKETPLACE / ".claude-plugin/marketplace.json").read_text())
    entry = next(e for e in manifest["plugins"] if e["name"] == "superpowers")
    assert entry["source"]["sha"] == VENDORED["superpowers"][1] and entry["version"] == "7.0.1"


# --- telemetry off -------------------------------------------------------------------------------------------------

TELEMETRY_OFF = {"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1",
                 "HYPERFRAMES_NO_AUTO_INSTALL": "1", "HYPERFRAMES_NO_OPTIONAL_INSTALL": "1",
                 "HYPERFRAMES_SKIP_SKILLS": "1", "SUPERPOWERS_DISABLE_TELEMETRY": "1"}


@pytest.mark.parametrize("agent", AGENTS)
def test_the_skills_telemetry_is_off_in_every_sandbox_by_default(tmp_path, agent):
    """hyperframes (its CLI and media-use's scripts: PostHog), its update checks and installs at run time, and
    superpowers' visual companion (a remote logo with its version) are switched off with the telemetry default."""
    env = s.telemetry_environment(args(tmp_path, agent))
    for name, value in TELEMETRY_OFF.items():
        assert env.get(name) == value, name
    # Always: an old --telemetry on is ignored (telemetry is always off since 0.1.95).
    assert set(TELEMETRY_OFF) <= set(s.telemetry_environment(args(tmp_path, agent, "--telemetry", "on")))


NODE = shutil.which("node")
PROBE = """
import { pathToFileURL } from "node:url";
let calls = 0;
globalThis.fetch = async (url) => { calls += 1; return { ok: true, status: 200, body: null, text: async () => "" }; };
const telemetry = await import(pathToFileURL(process.argv[2]).href);
await telemetry.track("media_use_resolve", { type: "image" });
console.log(JSON.stringify({ calls, optedOut: telemetry.optedOut() }));
"""


@pytest.mark.skipif(NODE is None, reason="needs node")
@pytest.mark.parametrize("opted_out", [True, False])
def test_the_vendored_hyperframes_telemetry_sends_nothing_with_sandbox_ais_environment(tmp_path, opted_out):
    """The opt-out proven on the vendored code itself: media-use's telemetry.mjs with the variables a sandbox gets
    calls no fetch at all; without them (the control) it would post to PostHog (here a stub, nothing leaves)."""
    script = tmp_path / "probe.mjs"
    script.write_text(PROBE)
    home = tmp_path / "probe-home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home)}
    if opted_out:
        env.update(s.telemetry_environment(args(tmp_path, "claude")))
    target = k.BUILTIN_KITS / "hyperframes/skills/media-use/scripts/lib/telemetry.mjs"
    result = subprocess.run([NODE, str(script), str(target)], env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    outcome = json.loads(result.stdout.strip().splitlines()[-1])
    assert outcome == ({"calls": 0, "optedOut": True} if opted_out else {"calls": 1, "optedOut": False})
    assert not (home / ".hyperframes").exists() or not opted_out  # opted out: not even an id is written


# --- the CLIs the skills need, installed when an image is built, never at run time ---------------------------------

im = load("images_for_vendored_skills", "sandbox/images.py")
RECIPE_PINS = {"hyperframes": ("hyperframes", "0.8.214", 125), "playwright": ("playwright", "1.65.2", 2)}


@pytest.mark.parametrize("recipe", sorted(RECIPE_PINS))
def test_the_cli_recipes_pin_every_npm_package_by_its_sha512(recipe):
    """sandbox/recipes/NAME: package.json names one exact version, the lockfile every package with its exact version,
    the registry's tarball and SHA-512, and no package needs an install script except esbuild's (which npm ci
    --ignore-scripts skips: its platform binary comes as an optional package of the lockfile)."""
    package, version, count = RECIPE_PINS[recipe]
    folder = im.RECIPE_FILES / recipe
    manifest = json.loads((folder / "package.json").read_text())
    assert manifest["dependencies"] == {package: version} and manifest["private"] is True
    lock = json.loads((folder / "package-lock.json").read_text())
    assert lock["lockfileVersion"] == 3 and lock["packages"][""]["dependencies"] == {package: version}
    entries = {path: entry for path, entry in lock["packages"].items() if path}
    assert len(entries) == count and entries[f"node_modules/{package}"]["version"] == version
    for path, entry in entries.items():
        assert re.fullmatch(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?", entry["version"]), path
        assert entry["resolved"].startswith("https://registry.npmjs.org/"), path
        assert re.fullmatch(r"sha512-[A-Za-z0-9+/]{86}==", entry["integrity"]), path
        assert not entry.get("hasInstallScript") or path == "node_modules/esbuild", path


@pytest.mark.parametrize("recipe", sorted(RECIPE_PINS))
def test_the_cli_recipes_build_from_the_lockfile_with_no_install_scripts_and_debians_browser(tmp_path, monkeypatch,
                                                                                             recipe):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    (tmp_path / "state/sandbox-ai").mkdir(parents=True)
    (tmp_path / "state/sandbox-ai/exposed.json").write_text("[]")
    lines = []
    assert im.main(["recipe", recipe, "--from", "claude"], out=lines.append) == 0
    document, fragment, files = im.load(recipe)
    assert im.errors(im.check(document, fragment, files)) == []
    assert "chromium" in document["apt"] and not document.get("npm")  # no `npm install -g` of a range
    assert {e["target"] for e in document["files"]} == {f"/opt/{recipe}/package.json",
                                                        f"/opt/{recipe}/package-lock.json"}
    assert files["package-lock.json"] == (im.RECIPE_FILES / recipe / "package-lock.json").read_bytes()
    text = im.containerfile(recipe, document, fragment)
    assert f"cd /opt/{recipe}" in text and "npm ci --omit=dev --ignore-scripts" in text
    assert "npm install" not in text and "playwright install" not in text and "curl" not in text
    if recipe == "hyperframes":
        assert "HYPERFRAMES_BROWSER_PATH=/usr/bin/chromium" in text and "ffmpeg" in document["apt"]
        assert "/usr/local/bin/hyperframes" in text  # what `npx hyperframes` runs instead of downloading it
    else:
        assert "PW_EXECUTABLE_PATH=/usr/bin/chromium" in text and "/usr/local/lib/node/playwright" in text


def test_the_packaging_ships_the_recipes_lockfiles_and_the_kits_markers():
    tomllib = pytest.importorskip("tomllib")
    patterns = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]["sandbox_ai"]
    assert "recipes/*/*.json" in patterns and "builtin/kits/**/*" in patterns
    assert "builtin/kits/*/*/.shared-skills" in patterns  # globs leave dot files out


# --- bughunter (Claude-BugHunter): the security-fix exceptions, the commands, the dashboard ----------------------

BUGHUNTER_FIXES = {
    "skills/hunt-graphql/SKILL.md": "18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5",
    "skills/offensive-osint/references/identity-fabric.md": "18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5",
    "skills/web2-recon/SKILL.md": "18670ab9dc9c171e2b198a2b7d3dadbc5e1d4af5",
    "skills/offensive-osint/scripts/dashboard.py": "396cf485af6d26986b349d891a9190e87f4147b2",
}
BUGHUNTER_COMMANDS = ["autopilot", "chain", "hunt", "intel", "memory-gc", "pickup", "recon", "remember", "report", "scope",
                      "surface", "token-scan", "triage", "validate", "web3-audit"]


def test_bughunter_takes_exactly_four_files_from_the_security_fix_commits():
    """Every file is from the pinned commit except the four of the fixes of 2026-11-29 (GHSA-7r2g-4cwq-g66g, GHSA-4wf7-g5hc-fwv5
    and GHSA-vf2h-gj32-wqpj), each with the fix commit recorded; nothing of upstream's engine, cbh, scripts or mcp."""
    document = provenance("bughunter")
    fixed = {path: entry["commit"] for path, entry in document["files"].items() if "commit" in entry}
    assert fixed == BUGHUNTER_FIXES
    exceptions = {entry["commit"]: entry for entry in document["upstream"]["exceptions"]}
    assert set(exceptions) == set(BUGHUNTER_FIXES.values())
    for entry in exceptions.values():
        assert entry["committed"].startswith("2026-11-29") and entry["advisory"].startswith("GHSA-")
    assert sorted(f for entry in exceptions.values() for f in entry["files"]) == sorted(BUGHUNTER_FIXES)
    for path in document["files"]:
        assert not path.split("/")[0].startswith(("engine", "cbh", "scripts", "mcp", "eval", "tests", ".github")), path
    for left in ("engine/", "cbh/", "scripts/", "mcp/"):
        assert left in document["left_out"]


def test_bughunter_no_longer_tells_agents_to_pip_install_the_quarantined_names():
    root = k.BUILTIN_KITS / "bughunter"
    banned = re.compile(r"\bpip3?\s+install\b(?:\s+-{1,2}\S+)*\s+(graphql-cop|trufflehog3)(?![\w./-])")
    for path in root.rglob("*"):
        if path.is_file() and path.suffix in (".md", ".py"):
            assert not banned.search(path.read_text()), path
    assert "git clone https://github.com/dolevf/graphql-cop" in (root / "skills/hunt-graphql/SKILL.md").read_text()


def test_bughunter_dashboard_binds_loopback_and_checks_the_host_header_of_every_request():
    """The OSINT dashboard returns the secrets it finds in any path it is given. Read as source, never run here: it
    binds 127.0.0.1 by default and, since the fix of GHSA-4wf7-g5hc-fwv5, do_GET and do_POST refuse a request whose Host
    is not the bound address (DNS rebinding) before they do anything else."""
    import ast
    source = (ROOT / "sandbox/builtin/kits/bughunter/skills/offensive-osint/scripts/dashboard.py").read_text()
    tree = ast.parse(source)
    assert 'ap.add_argument("--host", default="127.0.0.1"' in source
    handler = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Handler")
    methods = {n.name: n for n in handler.body if isinstance(n, ast.FunctionDef)}
    for name in ("do_GET", "do_POST"):
        first = methods[name].body[0]
        assert isinstance(first, ast.If) and "_host_ok" in ast.unparse(first.test), name
        assert isinstance(first.body[0], ast.Return), name
    allowed = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_host_allowed")
    assert "not host_header" in ast.unparse(allowed) and "server_address" in ast.unparse(allowed)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not imported & {"socket", "ssl", "urllib", "requests", "http.client", "ftplib", "smtplib"}


@pytest.mark.parametrize("agent,folder", [("claude", ".claude/commands"), ("opencode", ".config/opencode/commands"),
                                          ("opencode2", ".config/opencode/commands")])
def test_bughunter_commands_are_staged_read_only_for_the_agents_that_take_commands(tmp_path, agent, folder):
    a = args(tmp_path, agent, "--kit", "bughunter")
    plan = s.kit_plan(a)
    assert sorted(plan["entries"]["commands"]) == sorted(f"{name}.md" for name in BUGHUNTER_COMMANDS)
    home, staging = tmp_path / "home", tmp_path / "staging"
    home.mkdir()
    mounts, notes, _ = s.prepare_kits(a, home, staging)
    mount = next(source for source, target, mode in mounts if target == f"/root/{folder}" and mode == "ro")
    for name in BUGHUNTER_COMMANDS:
        upstream = provenance("bughunter")["files"][f"{agent}/commands/{name}.md"]
        assert upstream["upstream"] == f"commands/{name}.md"
        assert hashlib.sha256((Path(mount) / f"{name}.md").read_bytes()).hexdigest() == upstream["sha256"]


def test_bughunter_brings_no_commands_or_prompts_to_codex_and_the_others(tmp_path):
    """Codex's prompts take $NAME as a named argument (recon.md is full of shell variables): none for Codex; the other
    agents have no commands folder at all."""
    for agent in AGENTS:
        if agent in ("claude", "opencode", "opencode2"):
            continue
        plan = s.kit_plan(args(tmp_path, agent, "--kit", "bughunter"))
        assert "commands" not in plan["entries"] and "prompts" not in plan["entries"]
        assert set(BUGHUNTER_SKILLS) <= set(plan["entries"]["skills"])


# --- cloudflare (cloudflare/skills): what is left out, what stays ------------------------------------------------

def test_cloudflare_kit_brings_no_mcp_server_manifest_or_run_time_installer():
    """cloudflare/skills names Cloudflare's remote MCP server in .mcp.json, mcp.json and mcp_config.json and ships
    plugin manifests for five tools: none of it is vendored (a kit adds no MCP server: `sandbox-ai mcp` does). Its
    turnstile-spin skill also has a script (persist-skill.sh) that clones the upstream repository's HEAD into a
    project at run time: left out, as are the tests and the Cursor rule."""
    root = k.BUILTIN_KITS / "cloudflare"
    document = provenance("cloudflare")
    left_out = set(document["left_out"])
    for name in (".mcp.json", "mcp.json", "mcp_config.json", "plugin.json", ".claude-plugin", ".codex-plugin",
                 ".cursor-plugin", ".antigravity-plugin", ".agents", "rules", ".github",
                 "skills/turnstile-spin/scripts/persist-skill.sh"):
        assert not (root / name).exists(), name
    assert {".mcp.json", "mcp.json", "mcp_config.json", "plugin.json", "rules/",
            "skills/turnstile-spin/scripts/persist-skill.sh"} <= left_out
    assert not [f for f in left_out if f.startswith("skills/") and "/tests/" not in f and not f.endswith(
        ("persist-skill.sh", "turnstile-spin/README.md"))], "only a script, a README and tests of skills are left out"
    present = {p.name for p in root.rglob("*") if p.is_file()}
    assert not present & {".mcp.json", "mcp.json", "mcp_config.json", "plugin.json", "marketplace.json"}
    assert sorted(p.name for p in (root / "skills/turnstile-spin/scripts").iterdir()) == [
        "auth-probe.sh", "validate.sh", "widget-create.sh"]
    for script in ("auth-probe.sh", "validate.sh", "widget-create.sh"):
        assert (root / "skills/turnstile-spin/scripts" / script).stat().st_mode & 0o111
        assert document["files"][f"skills/turnstile-spin/scripts/{script}"]["mode"] == "100755"


def test_cloudflare_kit_has_no_second_security_audit_and_no_name_clash_with_the_other_kits():
    """security-audit is cloudflare/security-audit-skill's, a kit of its own; cloudflare/skills holds no skill of that
    name. No skill name is brought by two kits (a start with all the kits at once would be refused)."""
    assert "security-audit" not in VENDORED["cloudflare"][2]
    assert not (k.BUILTIN_KITS / "cloudflare/skills/security-audit").exists()
    seen = {}
    for kit, (_, _, names) in VENDORED.items():
        for name in names:
            assert name not in seen, f"{name}: {seen[name]} and {kit}"
            seen[name] = kit
    assert not {"sandbox-ai", "sandbox-example"} & set(VENDORED["cloudflare"][2])


@pytest.mark.parametrize("agent", AGENTS)
def test_cloudflare_kit_through_the_real_entry_point_dry_start(tmp_path, agent):
    """`sandbox-ai AGENT --kit cloudflare --dry-run` (the launcher as a user runs it) lists the kit as a source and
    the 24 skills for the agent; without --kit none of them."""
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home)}
    base = [str(ROOT / "sandbox-ai"), agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--dry-run"]
    on = subprocess.run(base + ["--kit", "cloudflare"], env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
    off = subprocess.run(base, env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
    assert on.returncode == 0 and off.returncode == 0, on.stderr + off.stderr
    plan = json.loads(on.stdout[on.stdout.index("{"):])["kits"]
    assert {"kit": "kit cloudflare", "path": str(k.BUILTIN_KITS / "cloudflare" / agent)} in plan["sources"]
    assert set(CLOUDFLARE_SKILLS) <= set(plan["entries"]["skills"])
    without = json.loads(off.stdout[off.stdout.index("{"):])["kits"]
    assert not set(CLOUDFLARE_SKILLS) & set(without["entries"]["skills"])
# --- trailofbits (trailofbits/skills): share-alike licence, plugin-bound skills left out, no tests or logos ------------

TRAILOFBITS_PLUGIN_BOUND = [
    "adjudicate-regression", "c-review", "code-improver", "dimensional-analysis", "hunt-regressions",
    "implement-patch", "patching-bugs", "pr-improver", "prepare-regression", "prove-patch", "regression-hunt",
    "replay-regression", "report-regressions", "reproduce-bug", "reproduce-regression", "rust-review",
    "skill-improver", "validate-bug", "zeroize-audit"]
# Left out for a different reason: chrome-mcp-troubleshooting is macOS-only (it edits Chrome's native-messaging files
# under ~/Library); supply-chain-risk-auditor runs `gh auth token` on every run and sends the token to api.github.com
# without asking (a sandbox may hold a canary login: sending it ends the run); yara-rule-authoring points at the
# plugin's README (`../../README.md#scripts`), which is not in the kit.
TRAILOFBITS_LEFT_OUT_OTHER = ["chrome-mcp-troubleshooting", "supply-chain-risk-auditor", "yara-rule-authoring"]


def test_trailofbits_is_share_alike_and_says_so_where_the_files_are_and_in_the_third_party_list():
    """The upstream licence is CC BY-SA 4.0 (one LICENSE, no plugin has its own): the kit keeps the text, names the
    author in NOTICE and says that share-alike applies to its files; THIRD-PARTY.md says the same."""
    root = k.BUILTIN_KITS / "trailofbits"
    document = provenance("trailofbits")
    assert document["upstream"]["license"] == "CC-BY-SA-4.0" and document["upstream"]["committed"][:10] == "2026-11-12"
    assert "Attribution-ShareAlike 4.0 International" in (root / "LICENSE").read_text()
    notice = (root / "NOTICE").read_text()
    assert "Trail of Bits" in notice and "ShareAlike" in notice and "creativecommons.org/licenses/by-sa/4.0" in notice
    third = (ROOT / "THIRD-PARTY.md").read_text()
    row = next(line for line in third.splitlines() if line.startswith("| trailofbits "))
    assert "github.com/trailofbits/skills" in row and "149d7b21f4067765b82e67029730b42d228ef4b4" in row
    assert "CC BY-SA 4.0" in row and "share-alike" in row.lower()
    assert ("Trail of Bits" in row)


def test_trailofbits_leaves_out_the_skills_that_need_files_outside_their_folder():
    """A kit's skills/NAME folder is all an agent gets: a skill that points at ../../agents, ../../scripts, a plugin
    workflow or the plugin's named subagents would find nothing, so these 19 are not vendored (three more are left out for their own reasons, TRAILOFBITS_LEFT_OUT_OTHER) (kit.json says why);
    constant-time-analysis is vendored with the analyzer it runs, placed in its own folder (the files are unchanged,
    only their place differs: `upstream` in kit.json)."""
    document = provenance("trailofbits")
    assert not (set(TRAILOFBITS_PLUGIN_BOUND) | set(TRAILOFBITS_LEFT_OUT_OTHER)) & set(document["skills"])
    for name in TRAILOFBITS_PLUGIN_BOUND + TRAILOFBITS_LEFT_OUT_OTHER:
        assert name in " ".join(document["left_out_reasons"]), name
    entry = document["files"]["skills/constant-time-analysis/ct_analyzer/analyzer.py"]
    assert entry["upstream"] == "plugins/constant-time-analysis/ct_analyzer/analyzer.py"
    for name, skill in document["skills"].items():
        assert skill.startswith("plugins/") and skill.endswith(f"/skills/{name}"), name
    root = k.BUILTIN_KITS / "trailofbits/skills"
    for path in root.rglob("SKILL.md"):
        text = path.read_text()
        assert "../../agents/" not in text and "../../scripts/" not in text and "../../workflows/" not in text, path


def test_trailofbits_brings_no_tests_logos_hooks_commands_or_manifests():
    root = k.BUILTIN_KITS / "trailofbits"
    for path in root.rglob("*"):
        relative = path.relative_to(root).as_posix()
        if not path.is_file() or not relative.startswith("skills/"):
            continue
        assert path.suffix != ".svg" and "/assets/" not in relative, relative
        # the one tests/ folder kept: constant-time-analysis' SKILL.md points at its known-answer triage samples
        assert ("/tests/" not in relative or "/ct_analyzer/tests/triage_samples/" in relative) \
            and not path.name.startswith("test_"), relative
        assert "/.calcifier/" not in relative and "hooks" not in relative.split("/"), relative
        assert path.name not in ("plugin.json", "marketplace.json", ".mcp.json", "hooks.json"), relative
    assert not list(root.glob("*/commands")) and not list(root.glob("*/agents")) and not list(root.glob("*/hooks"))
    # every codex metadata file kept names no icon (the logo it would point at is left out)
    for path in (root / "skills").rglob("openai.yaml"):
        assert "icon_" not in path.read_text(), path


def test_trailofbits_vendored_files_hold_no_hidden_unicode_or_binary_data():
    """No NUL byte, every file UTF-8; the only invisible characters are the three the review looked at: a zero width
    joiner inside a family emoji (sharp-edges' Swift page) and a zero width space before a ``` fence that must not
    close the example it sits in (the two ANALYSIS_FORMAT.md)."""
    root = k.BUILTIN_KITS / "trailofbits/skills"
    hidden = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad]")
    found = {}
    for path in root.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert b"\0" not in data, path
            found_here = hidden.findall(data.decode("utf-8"))
            if found_here:
                found[path.relative_to(root).as_posix()] = sorted(set(found_here))
    assert found == {"audit-context-building/resources/ANALYSIS_FORMAT.md": ["\u200b"],
                     "spec-to-code-compliance/resources/ANALYSIS_FORMAT.md": ["\u200b"],
                     "sharp-edges/references/lang-swift.md": ["\u200d"]}
    for name in ("audit-context-building", "spec-to-code-compliance"):
        for line in (root / name / "resources/ANALYSIS_FORMAT.md").read_text(encoding="utf-8").splitlines():
            if "\u200b" in line:
                assert line.startswith("\u200b```"), line


@pytest.mark.parametrize("agent", ["claude", "codex", "opencode", "goose", "nanobot"])
def test_trailofbits_through_the_real_entry_point_a_dry_run_shows_its_skills_for_each_agent(tmp_path, capsys, agent):
    """`sandbox-ai AGENT --kit trailofbits --dry-run` (launch(), the CLI's entry) lists the kit as a source and every one
    of its 75 skills among the agent's entries; without --kit none of them is there."""
    assert s.launch([agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--kit", "trailofbits",
                     "--dry-run"]) == 0
    plan = json.loads(capsys.readouterr().out)["kits"]
    assert {"kit": "kit trailofbits", "path": str(k.BUILTIN_KITS / "trailofbits" / agent)} in plan["sources"]
    assert len(TRAILOFBITS_SKILLS) == 75 and set(TRAILOFBITS_SKILLS) <= set(plan["entries"]["skills"])
    assert s.launch([agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--dry-run"]) == 0
    plain = json.loads(capsys.readouterr().out)["kits"]
    assert not set(TRAILOFBITS_SKILLS) & set(plain["entries"]["skills"])
# --- osint (Claude-OSINT): the one skill that ships, the seven that cannot, the one bughunter has -----------------

def test_osint_ships_seven_skills_and_leaves_out_the_two_that_bughunter_has():
    """Claude-OSINT has nine skills. Seven ship (six of them have a description over 1024 characters: the staged copy
    gets it shortened for the agents that have that limit, the file stays upstream's); osint-methodology and
    offensive-osint are bughunter's skill names (`--kit osint --kit bughunter` must work) and are left out, each with
    its reason in kit.json. Of the six, only the SKILL.md ships: the READMEs are repository documentation."""
    document = provenance("osint")
    assert sorted(document["skills"]) == OSINT_SKILLS
    reasons = document["left_out_reasons"]
    for skill in OSINT_LEFT_OUT_NAMES:
        assert f"skills/{skill}/" in document["left_out"] and "bughunter" in reasons[f"skills/{skill}/"], skill
        assert not (k.BUILTIN_KITS / "osint/skills" / skill).exists()
        assert (k.BUILTIN_KITS / "bughunter/skills" / skill / "SKILL.md").is_file()
    assert "graphql-cop" in reasons["skills/offensive-osint/"]  # upstream's edition has the unfixed install line
    for skill in OSINT_LONG:
        assert f"skills/{skill}/" not in document["left_out"], skill  # no longer left out for its description
        assert len(front_matter(k.BUILTIN_KITS / "osint/skills" / skill / "SKILL.md")["description"]) > 1024
        assert sorted(p.name for p in (k.BUILTIN_KITS / "osint/skills" / skill).iterdir()) == ["SKILL.md"]
        assert f"skills/{skill}/README.md" in document["left_out"] and reasons[f"skills/{skill}/README.md"]
        assert document["files"][f"skills/{skill}/SKILL.md"]["mode"] == "100644"


def test_no_two_builtin_kits_ship_a_skill_of_the_same_name():
    """kits.scan refuses a skill that comes from two kits named at one start: so no built-in kit may share a skill name
    with another (the kit osint left out osint-methodology and offensive-osint, which bughunter has)."""
    seen = {}
    for kit in k.kit_names(k.BUILTIN_KITS):
        for folder in sorted((k.BUILTIN_KITS / kit / "skills").glob("*")) if (k.BUILTIN_KITS / kit / "skills").is_dir() else []:
            assert seen.setdefault(folder.name, kit) == kit, f"{folder.name}: {seen[folder.name]} and {kit}"


@pytest.mark.parametrize("agent", AGENTS)
def test_osint_and_bughunter_named_together_give_the_agent_both_sets(tmp_path, agent):
    plan = s.kit_plan(args(tmp_path, agent, "--kit", "osint", "--kit", "bughunter"))
    assert {"osint-autopilot", "osint-methodology", "offensive-osint"} <= set(plan["entries"]["skills"])


@pytest.mark.parametrize("agent", AGENTS)
def test_osint_dry_run_through_the_launcher_shows_its_skill_for_every_agent(tmp_path, capsys, agent):
    """The real entry point: a dry run of a start with --kit osint plans osint-autopilot for the agent's skills folder
    and the kit as a source; nothing of it without the flag."""
    base = [agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--dry-run"]
    assert s.launch([*base, "--kit", "osint"]) == 0
    plan = json.loads(capsys.readouterr().out)["kits"]
    assert {"kit": "kit osint", "path": str(k.BUILTIN_KITS / "osint" / agent)} in plan["sources"]
    assert "osint-autopilot" in plan["entries"]["skills"]
    assert s.launch(base) == 0
    assert "osint-autopilot" not in json.loads(capsys.readouterr().out)["kits"]["entries"]["skills"]


@pytest.mark.parametrize("agent", ["codex", "opencode", "claude"])
def test_osint_and_bughunter_dry_run_then_staged_descriptions_through_the_launcher(tmp_path, capsys, agent):
    """The real entry point, both kits named: no skill-name clash; the dry run plans all seven osint skills and, where
    the agent has the 1024-character limit (Codex, OpenCode), says that their long descriptions are shortened at
    install; what a start stages has at most 1024 characters there and the full text for Claude Code."""
    base = [agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--dry-run", "--kit", "osint", "--kit", "bughunter"]
    assert s.launch(base) == 0
    plan = json.loads(capsys.readouterr().out)["kits"]
    assert set(OSINT_SKILLS) | {"osint-methodology", "offensive-osint"} <= set(plan["entries"]["skills"])
    notes = [note for note in plan["notes"] if "description" in note and "1024" in note]
    assert sorted(re.search(r"skill ([\w-]+):", note).group(1) for note in notes) == \
        (sorted(OSINT_LONG) if agent != "claude" else [])
    a = args(tmp_path, agent, "--kit", "osint", "--kit", "bughunter")
    home, staging = tmp_path / "home", tmp_path / "staging"
    home.mkdir()
    mounts, start_notes, _ = s.prepare_kits(a, home, staging)
    skills_mount = Path(next(source for source, target, mode in mounts
                             if target == f"/root/{k.LAYOUT[agent]['skills']}" and mode == "ro"))
    for skill in OSINT_LONG:
        source = front_matter(k.BUILTIN_KITS / "osint/skills" / skill / "SKILL.md")["description"]
        staged = front_matter(skills_mount / skill / "SKILL.md")["description"]
        assert len(source) > 1024
        if agent == "claude":
            assert staged == source
        else:
            assert 0 < len(staged) <= 1024 and staged.endswith("\u2026") and source.startswith(staged[:-1]), skill
    assert (skills_mount / "osint-methodology/SKILL.md").is_file() and (skills_mount / "offensive-osint/SKILL.md").is_file()
    assert any("shortened" in note for note in start_notes) == (agent != "claude")


def test_osint_and_bughunter_dry_run_by_the_command_itself(tmp_path):
    """./sandbox-ai codex --kit osint --kit bughunter --dry-run, as a process: the plan and the note on the shortening."""
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "c"), "XDG_STATE_HOME": str(tmp_path / "s"),
           "XDG_DATA_HOME": str(tmp_path / "d"), "XDG_RUNTIME_DIR": str(tmp_path / "r"), "XDG_CACHE_HOME": str(tmp_path / "k")}
    env.pop("SANDBOX_AI_RUN", None)
    (tmp_path / "r").mkdir()
    (tmp_path / "w").mkdir()
    result = subprocess.run([str(ROOT / "sandbox-ai"), "codex", "--kit", "osint", "--kit", "bughunter", "--dry-run",
                             "--workspace", str(tmp_path / "w"), "--no-tmux", "--no-auth"], capture_output=True, text=True,
                            env=env, timeout=120, stdin=subprocess.DEVNULL)
    assert result.returncode == 0, result.stderr
    plan = json.loads(result.stdout)["kits"]
    assert "org-attack-surface" in plan["entries"]["skills"] and "comes from both" not in result.stderr
    assert sum("description" in n and "shortened" in n for n in plan["notes"]) == len(OSINT_LONG)


def test_osint_has_both_upstream_licences_and_says_which_covers_what():
    """Code (the scripts) is MIT, skill content (SKILL.md, README, wordlist) CC BY 4.0: both licence files ship and the
    NOTICE gives the attribution."""
    root = k.BUILTIN_KITS / "osint"
    document = provenance("osint")
    for name in ("LICENSE", "LICENSE-CONTENT"):
        assert document["files"][name]["upstream"] == name
    assert "MIT License" in (root / "LICENSE").read_text()
    assert "Attribution 4.0 International" in (root / "LICENSE-CONTENT").read_text()
    assert "MIT" in document["upstream"]["license"] and "CC BY 4.0" in document["upstream"]["license"]
    notice = (root / "NOTICE").read_text()
    assert "Sachin Sharma" in notice and "CC BY 4.0" in notice and "LICENSE-CONTENT" in notice


def test_osint_autopilot_scripts_are_the_pinned_ones_and_the_test_script_is_left_out():
    document = provenance("osint")
    scripts = sorted(path for path in document["files"] if path.startswith("skills/osint-autopilot/scripts/"))
    assert scripts == [f"skills/osint-autopilot/scripts/{name}" for name in (
        "build_xlsx.py", "findings_gen.py", "host_enum.workflow.js", "recon_pipeline.sh", "requirements.txt",
        "wordlist.txt")]
    assert "skills/osint-autopilot/scripts/test_domain_guard.sh" in document["left_out"]
    for left in (".claude/", ".githooks/", ".github/", "tests/", "assets/", "scripts/", "docs/", "examples/"):
        assert left in document["left_out"]


# --- review of 0.2.83 (kits): what a shipped file may point at, what the READMEs and the review say ---------------

# Skills left out of specterops after the review: they send the agent to files that are not in the kit, or are the
# Cobalt Strike Aggressor function documentation converted from Fortra's (copyright Fortra, no licence to redistribute)
# and the skills that cannot work without it. name -> a phrase its reason in kit.json holds.
SPECTEROPS_LEFT_OUT_REVIEW = {
    "phishing-pretext": "persuasion-principles", "vishing-pretext": "persuasion-principles",
    "pretext-brainstormer": "persuasion-principles", "credential-harvest-landing-page-copy": "persuasion-principles",
    "phishing-email-html": "persuasion-principles", "phishing-campaign-builder": "five pretext skills",
    "bloodhound-analysis": "../../references", "cobalt-strike-aggressor-development": "Fortra",
    "cobalt-strike-aggressor-reference": "cobalt-strike-aggressor-development",
    "cobalt-strike-malleable-c2-development": "Fortra"}

# A relative path outside the skill's own folder that is not in the kit, or a plugin-root variable. (kit, file below
# skills/) -> why it stays. Every entry must still be needed (no dead entries).
DANGLING_ALLOWED = {
    # attack payload strings, not references
    ("bughunter", "enterprise-vpn-attack/SKILL.md"): "path-traversal payloads (../../../var/log/pan/test.txt)",
    ("bughunter", "hunt-file-upload/SKILL.md"): "path-traversal payloads (../../../var/www/html/)",
    ("bughunter", "hunt-lfi/SKILL.md"): "path-traversal payloads (../../)",
    # informational links of a skill's README or a table cell to the upstream repository's own files; the skill works
    ("bughunter", "hunt-http-smuggling/SKILL.md"): "a table cell links the upstream's verification note",
    ("bughunter", "offensive-osint/README.md"): "README links to the upstream repository's README, tests and LICENSE",
    ("bughunter", "osint-methodology/README.md"): "README links to the upstream repository's README, tests and LICENSE",
    ("design-system", "design-system/SKILL.md"): "an optional note: see CONNECTORS.md of the upstream plugin",
    # hyperframes: plugin launcher and examples of the upstream monorepo (reviewed in 0.1.94; the launcher is never chosen)
    ("hyperframes", "hyperframes/scripts/plugin-cli.mjs"): "locates the upstream plugin root; the launcher is not used",
    ("hyperframes", "media-use/scripts/resolve.mjs"): "locates the upstream package root in its own checkout",
    ("hyperframes", "remotion-to-hyperframes/references/eval.md"): "the upstream's eval harness commands",
    ("hyperframes", "slideshow/references/standalone-harness.md"): "an HTML example that loads the monorepo's built player",
    ("playwright-skill", "playwright-skill/package.json"): "an npm test script of the upstream repository, never run",
    # osint: the companion skills osint-methodology and offensive-osint come with the kit bughunter (--kit bughunter)
    ("osint", "osint-autopilot/README.md"): "../osint-methodology/ and ../offensive-osint/: bughunter's skills",
    ("osint", "continuous-exposure-monitoring/SKILL.md"): "../osint-methodology/ and ../offensive-osint/: bughunter's skills",
    ("osint", "identity-provider-recon/SKILL.md"): "../osint-methodology/ and ../offensive-osint/: bughunter's skills",
    ("osint", "org-attack-surface/SKILL.md"): "../osint-methodology/ and ../offensive-osint/: bughunter's skills",
    # trailofbits: the workflow route needs the plugin root; the skill's own phases 1-4 work by hand
    ("trailofbits", "semgrep-rule-variant-creator/SKILL.md"): "${CLAUDE_PLUGIN_ROOT}: the workflow route; works by hand",
}
RELATIVE_REFERENCE = re.compile(r"(?<![\w./~$}-])((?:\.\./)+[\w@%+.-]+(?:/[\w@%+.-]+)*/?)")
PLUGIN_ROOT_VARIABLE = re.compile(r"\$\{?[A-Z][A-Z_]*PLUGIN_ROOT\}?")
REFERENCE_SUFFIXES = {".md", ".py", ".js", ".mjs", ".cjs", ".sh", ".json", ".jsonl", ".txt", ".yaml", ".yml", ".sl",
                      ".ps1", ".toml"}


MARKDOWN_LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")


def dangling_references(root=None):
    """{(kit, path below skills/): [reference]} for every text file of a built-in kit's skills/ that names a relative path
    (`../x`) which leaves the file's own skill folder and is not a file or folder of the kit, or a PLUGIN_ROOT variable
    (a plugin's own folder, which a kit's flat skills/ never is). Only paths that look like a file or a folder (a
    suffix of a document or script, or a trailing slash) count: `../../../etc/passwd` is not a reference. A SKILL.md's
    markdown link to a file of its own folder that the kit does not have counts too (a left-out reference). ROOT: the
    folder of the kits (the built-in ones)."""
    root = root or k.BUILTIN_KITS
    found = {}
    for kit in sorted(p.name for p in root.iterdir() if (p / "skills").is_dir()):
        base = root / kit / "skills"
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            try:
                text = path.read_text()
            except (UnicodeDecodeError, OSError):
                continue
            relative = path.relative_to(base).as_posix()
            skill = relative.split("/")[0]
            hits = [m.group(0) for m in PLUGIN_ROOT_VARIABLE.finditer(text)]
            if path.name == "SKILL.md" and path.parent.parent == base:
                for link in MARKDOWN_LINK.findall(text):
                    if re.fullmatch(r"[\w@%+./-]+", link) and not re.match(r"[a-z][a-z0-9+.-]*:|/", link) \
                            and Path(link).suffix in REFERENCE_SUFFIXES \
                            and not (base / posixpath.normpath(posixpath.join(skill, link))).exists():
                        hits.append(link)
            for match in RELATIVE_REFERENCE.finditer(text):
                target = match.group(1)
                if Path(target.rstrip("/")).suffix not in REFERENCE_SUFFIXES and not target.endswith("/"):
                    continue
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(relative), target))
                if resolved.startswith("..") or (resolved.split("/")[0] != skill and not (base / resolved).exists()):
                    hits.append(target)
            if hits:
                found[(kit, relative)] = sorted(set(hits))
    return found


def test_no_shipped_file_of_a_builtin_kit_points_at_a_file_the_kit_does_not_have():
    """A kit's skills/NAME is all an agent gets (skills sit side by side in one folder): a `../../references/...` or a
    `${CLAUDE_PLUGIN_ROOT}` in a shipped file leads nowhere. Such a skill is left out (kit.json), unless the reference is
    one of DANGLING_ALLOWED, each with its reason (a payload string, an informational link, a documented route)."""
    found = dangling_references()
    assert {key: hits for key, hits in found.items() if key not in DANGLING_ALLOWED} == {}
    assert sorted(set(DANGLING_ALLOWED) - set(found)) == [], "an allowed reference that no longer exists: drop its entry"


def test_the_dangling_reference_check_catches_a_skill_md_that_links_a_left_out_reference(tmp_path):
    """A SKILL.md that says `[Profiles](./references/malleable-c2/index.md)` when the kit left that file out is found;
    with the file there, or with an outside link (https:), it is not."""
    skill = tmp_path / "demo/skills/a"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: a\ndescription: d\n---\n[Profiles](./references/malleable-c2/index.md) "
                                    "and [site](https://example.org/x.md)\n")
    assert dangling_references(tmp_path) == {("demo", "a/SKILL.md"): ["./references/malleable-c2/index.md"]}
    (skill / "references/malleable-c2").mkdir(parents=True)
    (skill / "references/malleable-c2/index.md").write_text("x")
    assert dangling_references(tmp_path) == {}


def test_the_left_out_skills_of_the_review_are_named_with_their_reason_and_not_in_the_kits():
    document = provenance("specterops")
    for name, why in SPECTEROPS_LEFT_OUT_REVIEW.items():
        assert name in document["left_out_skills"] and why in document["left_out_skills"][name], name
        assert name not in document["skills"] and not (k.BUILTIN_KITS / "specterops/skills" / name).exists()
        assert not any(path.startswith(f"skills/{name}/") for path in document["files"]), name
    assert not list((k.BUILTIN_KITS / "specterops/skills").glob("cobalt-strike-aggressor-*"))
    assert len(document["skills"]) == len(SPECTEROPS_SKILLS) == 60
    trail = provenance("trailofbits")
    for name, plugin in (("supply-chain-risk-auditor", "supply-chain-risk-auditor"), ("yara-rule-authoring", "yara-authoring")):
        key = f"plugins/{plugin}/skills/{name}"
        assert key in trail["left_out"] and key in trail["left_out_reasons"], name
        assert name not in trail["skills"] and not (k.BUILTIN_KITS / "trailofbits/skills" / name).exists()
        assert not any(path.startswith(f"skills/{name}/") for path in trail["files"]), name
    reasons = trail["left_out_reasons"]
    assert "gh auth token" in reasons["plugins/supply-chain-risk-auditor/skills/supply-chain-risk-auditor"]
    assert "api.github.com" in reasons["plugins/supply-chain-risk-auditor/skills/supply-chain-risk-auditor"]
    assert "README.md" in reasons["plugins/yara-authoring/skills/yara-rule-authoring"]
    assert len(trail["skills"]) == len(TRAILOFBITS_SKILLS) == 75


def words(text):
    return " ".join(text.split())


def test_the_specterops_notice_says_which_licence_covers_what():
    """Apache-2.0 does not cover everything: the OWASP-based summaries (CC BY-SA 4.0), OpenSSF's guide (CC BY 4.0), the
    condensed C++ Core Guidelines and the MITRE and Cobalt Strike Beacon interpreter files each have their own terms;
    Fortra's Aggressor documentation is not vendored."""
    notice = words((k.BUILTIN_KITS / "specterops/NOTICE").read_text())
    for needed in ("owasp-security-code-review", "OWASP", "CC BY-SA 4.0", "share-alike", "openssf-python-review",
                   "CC BY 4.0", "cpp-core-guidelines", "C++ Core Guidelines", "Fortra", "not vendored"):
        assert needed in notice, needed
    assert "It covers every vendored file except" not in notice, "the sentence was too broad"
    third = words((ROOT / "THIRD-PARTY.md").read_text())
    assert "60 of 81" in third and "75 skills" in third


def test_the_kit_readmes_and_the_review_say_what_the_files_do():
    """Findings of the review of 0.2.83 that cannot be fixed in a vendored file are said where the human reads."""
    osint = words((k.BUILTIN_KITS / "osint/README.md").read_text())
    for needed in ("recon_pipeline.sh", "169.254.169.254", "nip.io", "build_xlsx.py", "Server", "Location", "=HYPERLINK",
                   "--kit bughunter", "osint-methodology", "prompt-injection"):
        assert needed in osint, needed
    trail = words((k.BUILTIN_KITS / "trailofbits/README.md").read_text())
    for needed in ("semgrep-rule-variant-creator", "{baseDir}", "supply-chain-risk-auditor", "gh auth token"):
        assert needed in trail, needed
    cloud = words((k.BUILTIN_KITS / "cloudflare/README.md").read_text())
    assert "turnstile-spin" in cloud and "step 11" in cloud and "prompt.md" in cloud
    spec = words((k.BUILTIN_KITS / "specterops/README.md").read_text())
    for needed in ("phishing-pretext", "Fortra", "bloodhound-analysis", "cobalt-strike-aggressor-development"):
        assert needed in spec, needed
    review = (ROOT / "docs/skills-review.md").read_text()
    section = review[review.index("\n## osint\n"):review.index("\n## supply-chain\n")]
    assert "none starts with `=`" not in section, "build_xlsx writes the target's Server and Location headers"
    for needed in ("169.254.169.254", "policy drop", 'oifname "lo" accept', "public_addresses", "=HYPERLINK",
                   "prompt-injection"):
        assert needed in words(section), needed
    cloud_section = review[review.index("\n## cloudflare\n"):review.index("\n## trailofbits\n")]
    assert "42a677c" in cloud_section and "hosted `prompt.md`" in words(cloud_section)


# --- elevenlabs (elevenlabs/skills): the key stays out of the sandbox, no maintainer skill, no MCP config ---------------

def test_elevenlabs_kit_brings_no_maintainer_skill_evaluations_or_mcp_configuration():
    """The maintainers' update-skills-from-changelog (it rewrites the repository's skills), the evaluations (two stub
    executables for npx and the CLI, a .pyc) and the hosted MCP server's configuration are left out, each with a reason;
    the 13 skills are markdown only: nothing in the kit is executable."""
    document = provenance("elevenlabs")
    for left in (".agents/", "evals/", "mcp.json", "logo.png", "README.md", ".env.example"):
        assert left in document["left_out"], left
        assert any(left.rstrip("/") in reason for reason in document["left_out_reasons"]), left
    root = k.BUILTIN_KITS / "elevenlabs"
    assert not list(root.rglob("update-skills-from-changelog")) and not (root / "mcp.json").exists()
    assert {entry["mode"] for entry in document["files"].values()} == {"100644"}
    assert {Path(name).suffix for name in document["files"] if name != "LICENSE"} == {".md"}
    assert "Copyright (c) 2024 ElevenLabs" in (root / "LICENSE").read_text()
    assert not {"sandbox-ai", "sandbox-example"} & set(ELEVENLABS_SKILLS)


def test_elevenlabs_kit_declares_the_api_key_its_skills_use():
    """kit.json "needs": the skills call api.elevenlabs.io with ELEVENLABS_API_KEY (the xi-api-key header): the
    start offers `--api-key api.elevenlabs.io=ELEVENLABS_API_KEY`, which keeps the key out of the sandbox."""
    assert provenance("elevenlabs")["needs"] == {"api_keys": ["api.elevenlabs.io=ELEVENLABS_API_KEY"]}
    assert k.kit_needs("elevenlabs") == {"api_keys": [("api.elevenlabs.io", "ELEVENLABS_API_KEY")]}
    assert k.kit_needs("cloudflare") == {"api_keys": []}  # no declaration: nothing offered
    readme = words((k.BUILTIN_KITS / "elevenlabs/README.md").read_text())
    for needed in ("--api-key api.elevenlabs.io=ELEVENLABS_API_KEY", "xi-api-key", "xi_api_key", "--allow-npm",
                   "elevenlabs-cli-installer.sh", "phone calls", "residency", "sandbox-ai mcp"):
        assert needed in readme, needed


@pytest.mark.parametrize("agent", ["claude", "codex", "opencode"])
def test_elevenlabs_dry_start_through_the_launcher_offers_the_key_until_it_is_given(tmp_path, agent):
    """`sandbox-ai AGENT --kit elevenlabs --dry-run`: the kit's 13 skills for the agent and a note that names the
    option the kit needs; with `--api-key api.elevenlabs.io=ELEVENLABS_API_KEY` (a kept secret) the note is gone,
    and with --secret-env alone it names the host that is still closed."""
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home), "SANDBOX_AI_SECRETS": "file",
           "SANDBOX_AI_SECRETS_PLAIN": "1"}
    kept = subprocess.run([str(ROOT / "sandbox-ai"), "secrets", "set", "ELEVENLABS_API_KEY"], input="sk_test_0123\n",
                          env=env, capture_output=True, text=True, timeout=60)
    assert kept.returncode == 0, kept.stderr
    base = [str(ROOT / "sandbox-ai"), agent, "--workspace", str(tmp_path / "work"), "--no-auth", "--dry-run",
            "--kit", "elevenlabs"]

    def plan(*options):
        done = subprocess.run(base + list(options), env=env, capture_output=True, text=True, timeout=120, cwd=tmp_path)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout[done.stdout.index("{"):])["kits"]
    offered = plan()
    assert {"kit": "kit elevenlabs", "path": str(k.BUILTIN_KITS / "elevenlabs" / agent)} in offered["sources"]
    assert set(ELEVENLABS_SKILLS) <= set(offered["entries"]["skills"])
    note = [n for n in offered["notes"] if n.startswith("kit elevenlabs:")]
    assert len(note) == 1 and "--api-key api.elevenlabs.io=ELEVENLABS_API_KEY" in note[0]
    assert "sandbox-ai secrets set ELEVENLABS_API_KEY" in note[0]
    given = plan("--api-key", "api.elevenlabs.io=ELEVENLABS_API_KEY")
    assert not [n for n in given["notes"] if n.startswith("kit elevenlabs:")]
    half = [n for n in plan("--secret-env", "ELEVENLABS_API_KEY")["notes"] if n.startswith("kit elevenlabs:")]
    assert len(half) == 1 and "--allow-host api.elevenlabs.io" in half[0]
    assert not [n for n in plan("--secret-env", "ELEVENLABS_API_KEY", "--allow-host", "api.elevenlabs.io")["notes"]
                if n.startswith("kit elevenlabs:")]


def test_elevenlabs_kits_list_and_show_through_the_real_command(tmp_path):
    """`sandbox-ai kits list --json` and `sandbox-ai kits show elevenlabs`, as a user runs them: the kit with its 13
    skills for every agent, off, and what it needs."""
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home)}
    listed = subprocess.run([str(ROOT / "sandbox-ai"), "kits", "list", "--json"], env=env, capture_output=True,
                            text=True, timeout=60)
    assert listed.returncode == 0, listed.stderr
    kit = next(x for x in json.loads(listed.stdout)["kits"] if x["name"] == "elevenlabs")
    assert kit["kind"] == "builtin" and set(kit["agents"]) == set(AGENTS)
    assert kit["agents"]["claude"]["skills"] == ELEVENLABS_SKILLS
    assert kit["needs"] == {"api_keys": ["api.elevenlabs.io=ELEVENLABS_API_KEY"]}
    assert kit["description"].startswith("ElevenLabs skills (ElevenLabs, MIT)")
    shown = subprocess.run([str(ROOT / "sandbox-ai"), "kits", "show", "elevenlabs"], env=env, capture_output=True,
                           text=True, timeout=60)
    assert shown.returncode == 0, shown.stderr
    assert "elevenlabs: built-in kit of sandbox-ai" in shown.stdout and "--kit elevenlabs" in shown.stdout
    assert "needs: --api-key api.elevenlabs.io=ELEVENLABS_API_KEY" in shown.stdout
    assert "text-to-speech" in shown.stdout and "codex" in shown.stdout
    other = subprocess.run([str(ROOT / "sandbox-ai"), "kits", "show", "cloudflare"], env=env, capture_output=True,
                           text=True, timeout=60)
    assert other.returncode == 0 and "needs:" not in other.stdout
