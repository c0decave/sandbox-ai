#!/usr/bin/env python3
"""How far each agent's reviewed release lags behind the newest release that is at least 14 days old.

  scripts/pin_age.py            the table: each agent's pin, its date, the newest release at least 14 days old
  scripts/pin_age.py --check    the same; exit status 1 when a pin is more than --days (14) behind it (the release
                                flow runs this: scripts/release.py, stage prepare)
  scripts/pin_age.py --json     the rows as JSON

sandbox-ai builds every agent at the release it reviewed (sandbox/Containerfile.AGENT's ARG, or the agent's module
VERSION where a lock and a telemetry review belong to it). A pin nobody raises rots: 0.2.87 pinned Claude Code
2.1.337 while the images built before carried 2.1.346 - a rebuild went older (live bug 2026-12-26). "Behind" is
the time between the pin's own publication and the newest release that has been out 14 days (sandbox-ai's rule for
third-party releases); a pre-release counts only for a pin that is one. Sources: registry.npmjs.org, pypi.org,
api.github.com (releases) - plain GET requests, nothing sent but the package names. Exit status 2: a registry could
not be read. Standard library only.
"""
import argparse
import datetime
import importlib.util
import json
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
AGE_DAYS = 14   # a third-party release is taken once it is this old (sandbox-ai's rule)
BEHIND_DAYS = 14  # --check fails for a pin further behind than this
SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(-[0-9A-Za-z.-]+)?")


def containerfile_arg(agent, name=None):
    text = (ROOT / "sandbox" / f"Containerfile.{agent}").read_text()
    found = re.search(rf"^ARG {(name or agent).upper()}_VERSION=(\S+)$", text, re.M)
    return found.group(1) if found else None


def module_value(agent, name="VERSION"):
    spec = importlib.util.spec_from_file_location(f"pin_age_{agent}", ROOT / "sandbox" / f"{agent}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, name)


# (agent, what, source kind, package or repository, where the pin is read)
PINS = (
    ("claude", "Claude Code", "npm", "@anthropic-ai/claude-code", lambda: containerfile_arg("claude")),
    ("codex", "Codex", "npm", "@openai/codex", lambda: containerfile_arg("codex")),
    ("opencode", "OpenCode", "npm", "opencode-ai", lambda: containerfile_arg("opencode")),
    ("opencode2", "OpenCode 2", "npm", "@opencode/cli", lambda: module_value("opencode2")),
    ("hermes", "Hermes", "github", "NousResearch/hermes-agent", lambda: module_value("hermes")),
    ("dsh", "DeepSeek Harness", "npm", "@deepseek-ai/dsh", lambda: module_value("dsh")),
    ("qwen", "Qwen Code", "npm", "@qwen-code/qwen-code", lambda: module_value("qwen")),
    ("goose", "Goose", "github", "aaif-goose/goose", lambda: module_value("goose")),
    ("openhands", "OpenHands Canvas", "npm", "@openhands/agent-canvas", lambda: module_value("openhands")),
    ("openhands-server", "OpenHands agent server", "pypi", "openhands-agent-server",
     lambda: module_value("openhands", "SERVER_VERSION")),
    ("nanobot", "nanobot", "pypi", "nanobot-ai", lambda: module_value("nanobot")),
    ("letta", "Letta Code", "npm", "@letta-ai/letta-code", lambda: module_value("letta")),
    ("pi", "Pi", "npm", "@earendil-works/pi-coding-agent", lambda: module_value("pi")),
    ("omp", "oh-my-pi", "npm", "@oh-my-pi/pi-coding-agent", lambda: module_value("omp")),
    ("vibe", "Mistral Vibe", "pypi", "mistral-vibe", lambda: module_value("vibe")),
    ("zcode", "ZCode", "github", "zai-org/ZCode", lambda: module_value("zcode")),
)
# The team image (Containerfile.team) holds Claude Code, Codex and OpenCode at the same pins as their own images.
TEAM = ("claude", "codex", "opencode")


def key(version):
    m = SEMVER.fullmatch(version)
    return (int(m[1]), int(m[2]), int(m[3]), 0 if m[4] else 1, m[4] or "") if m else None


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(datetime.timezone.utc)


def get_json(url, timeout=60):
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "sandbox-ai-pin-age"})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https registries
        return json.loads(response.read())


def releases(kind, package, fetch=get_json):
    """{version: publication time (UTC)} of PACKAGE at its registry."""
    if kind == "npm":
        times = fetch("https://registry.npmjs.org/" + urllib.parse.quote(package, safe="@"))["time"]
        return {v: when(t) for v, t in times.items() if key(v)}
    if kind == "pypi":
        found = fetch(f"https://pypi.org/pypi/{package}/json")["releases"]
        return {v: min(when(f["upload_time_iso_8601"]) for f in files) for v, files in found.items()
                if files and key(v)}
    found = {}
    for page in range(1, 6):  # (nightly "canary" pre-releases crowd a page: a few pages back)
        rows = fetch(f"https://api.github.com/repos/{package}/releases?per_page=100&page={page}")
        found.update({row["tag_name"].lstrip("v"): when(row["published_at"]) for row in rows
                      if isinstance(row, dict) and row.get("published_at") and not row.get("draft")
                      and not row.get("prerelease") and key(row["tag_name"])})
        if len(rows) < 100:
            break
    return found


def row(agent, what, kind, package, pin, now, fetch=get_json, age=AGE_DAYS):
    """The facts of one pin: its date, the newest release out AGE days, how many days the pin is behind it."""
    pin = pin.lstrip("v")
    found = releases(kind, package, fetch)
    prerelease = bool(SEMVER.fullmatch(pin) and SEMVER.fullmatch(pin)[4])
    # (a calendar-numbered tag, 2026.9.24, beside X.Y.Z releases: an older scheme, not a newer release)
    calendar = key(pin)[0] >= 1000
    aged = [v for v, t in found.items() if t <= now - datetime.timedelta(days=age)
            and (prerelease or not SEMVER.fullmatch(v)[4]) and (key(v)[0] >= 1000) == calendar]
    newest = max(aged, key=key) if aged else None
    pinned_at = found.get(pin)
    behind = None
    if newest and pinned_at and key(newest) > key(pin):
        behind = max((found[newest] - pinned_at).days, 0)
    return {"agent": agent, "what": what, "source": f"{kind}:{package}", "pin": pin,
            "pin_date": pinned_at.date().isoformat() if pinned_at else None,
            "newest_aged": newest, "newest_aged_date": found[newest].date().isoformat() if newest else None,
            "behind_days": behind if behind is not None else 0 if newest else None}


def team_problems():
    """Containerfile.team's pins that differ from the agents' own images' (they are one review)."""
    return [f"Containerfile.team pins {agent} {containerfile_arg('team', agent)}, Containerfile.{agent} "
            f"{containerfile_arg(agent)}" for agent in TEAM if containerfile_arg("team", agent) != containerfile_arg(agent)]


def main(argv=None, fetch=get_json, now=None, out=print):
    parser = argparse.ArgumentParser(prog="pin_age.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="exit status 1 when a pin is further behind than --days")
    parser.add_argument("--days", type=int, default=BEHIND_DAYS, help=f"days a pin may lag (default {BEHIND_DAYS})")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    rows, failed = [], []
    for agent, what, kind, package, pin in PINS:
        try:
            rows.append(row(agent, what, kind, package, pin(), now, fetch))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            failed.append(f"{agent} ({kind}:{package}): {exc}")
    stale = [r for r in rows if r["behind_days"] is not None and r["behind_days"] > args.days]
    problems = team_problems()
    if args.json:
        out(json.dumps({"rows": rows, "stale": [r["agent"] for r in stale], "failed": failed, "team": problems},
                       indent=2))
    else:
        for r in rows:
            mark = "STALE" if r in stale else "ok"
            out(f"{mark:5} {r['agent']:16} {r['pin']:14} {r['pin_date'] or '?':10}  newest 14+ days old: "
                f"{r['newest_aged'] or '?'} ({r['newest_aged_date'] or '?'}), {r['behind_days']} days behind")
        for line in failed:
            out(f"ERROR not read: {line}")
        for line in problems:
            out(f"ERROR {line}")
    if failed:
        return 2
    if args.check and (stale or problems):
        if not args.json:
            out(f"pin_age: {len(stale)} reviewed pin(s) more than {args.days} days behind the newest release that is "
                f"{AGE_DAYS} days old: " + ", ".join(f"{r['agent']} {r['pin']} -> {r['newest_aged']}" for r in stale)
                + " (review and raise them: their Containerfile ARG or module VERSION, the lock)")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
