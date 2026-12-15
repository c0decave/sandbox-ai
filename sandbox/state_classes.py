"""What of a kept start's HOME is precious and what the tools make again (one classification for gc, the packing of
a HOME and the copying or moving of a start).

A kept start keeps its HOME (state/sandbox-ai/sessions/ID/home). Most of what grows there is not the start's own:
download caches (pip, uv, npm, Cargo, Go, Playwright's browsers ...), models, toolchains and build output, which the
tools fetch or build again when they are needed. What matters is small: the agent's conversations and memory, its
settings and logins, the shell's start files and the agent's own work. This module names both sides:

  regenerable(RELATIVE, tiers=None)  the reason (text) when the path below the HOME is, or lies in, something the
                                     tools make again (and nothing precious holds it), else None
  precious(RELATIVE)                 the reason when it is, or lies in, something that must never be removed or
                                     left out: conversations, memory, settings, logins, the shell's files
  classify(RELATIVE)                 {"class", "what", "reason"} of one path: precious, caches, models, toolchains,
                                     build or work (everything else: the agent's own work - never regenerable)
  cache_paths(TIERS)                 the folders gc --caches empties, a start's end drops and packing leaves out
  breakdown(HOME)                    what a HOME holds by class, with the biggest items (gc --report)

Tiers of what is regenerable ("cache" is the default of every automatic cleanup):
  cache      download caches the tools fill again on their own (pip, uv, npm, Yarn, pnpm, Bun, Cargo's registry,
             Go's module cache, Gradle, Maven, Playwright's and Puppeteer's browsers ...)
  models     downloaded models (Hugging Face, PyTorch hub): fetched again, but large and slow - only on request
  toolchain  rustup, nvm, SDKMAN, pyenv, uv's Pythons ... - installed again by their tools; only on request
  build      node_modules, __pycache__, test and linter caches ... by folder name

Conservative by design: a path is regenerable only when it is named here; the folder holding it (".cache", ".cargo")
is not; a path inside anything precious is never regenerable, whatever its name (a node_modules below .claude);
a path that is absolute, holds "..", or is empty is neither. Standard library only.
"""
import collections
import contextlib
import os
import stat
import time

CACHE, MODELS, TOOLCHAIN, BUILD = "cache", "models", "toolchain", "build"
TIERS = (CACHE, MODELS, TOOLCHAIN, BUILD)
DEFAULT_TIERS = (CACHE,)   # what the automatic cleanups (a start's end, plain gc, the daily pass) take
CLASSES = ("precious", "caches", "models", "toolchains", "build", "work")
CLASS_OF_TIER = {CACHE: "caches", MODELS: "models", TOOLCHAIN: "toolchains", BUILD: "build"}
TITLES = {"precious": "precious: conversations, memory, settings, logins",
          "caches": "download caches (made again by the tools)",
          "models": "downloaded models (fetched again)",
          "toolchains": "toolchains (installed again by their tools)",
          "build": "build output and temp (made again by a build)",
          "work": "the agent's own work and everything else"}

# Download caches: (path below the HOME, what). Never a transcript, a setting, a login or the agent's work.
CACHES = (
    (".cache/pip", "pip"), (".cache/uv", "uv"), (".npm/_cacache", "npm"), (".cache/go-build", "Go build cache"),
    (".cache/yarn", "Yarn"), (".bun/install/cache", "Bun"), (".cache/pnpm", "pnpm"),
    (".cache/node-gyp", "node-gyp"), (".cache/puppeteer-tmp", "Puppeteer temp"),
    (".npm/_npx", "npx"), (".npm/_logs", "npm logs"), (".yarn/berry/cache", "Yarn Berry"),
    (".local/share/pnpm/store", "pnpm store"), (".cargo/registry", "Cargo registry"),
    (".cargo/git", "Cargo git checkouts"), ("go/pkg/mod", "Go modules"), (".gradle/caches", "Gradle"),
    (".m2/repository", "Maven"), (".cache/pre-commit", "pre-commit"),
    (".nuget/packages", "NuGet"), (".cache/deno", "Deno"), (".cache/composer", "Composer"),
    (".cache/typescript", "TypeScript"), (".cache/bazel", "Bazel"),
    (".cache/pypoetry/cache", "Poetry"), (".cache/pypoetry/artifacts", "Poetry"),
)
# Downloaded models.
MODELS_PATHS = ((".cache/huggingface", "Hugging Face"), (".cache/torch", "PyTorch hub"))
# Toolchains (installed again by their tools; never "go", the GOPATH with the agent's sources, nor .cargo, .local/lib,
# .gradle, .m2: they hold more than a toolchain).
TOOLCHAINS = ((".rustup", "rustup (Rust)"), (".nvm", "nvm (Node.js)"), (".sdkman", "SDKMAN"), (".pyenv", "pyenv"),
              (".local/share/uv", "uv (Pythons, tools)"), (".local/share/mise", "mise"), (".asdf", "asdf"),
              (".volta", "Volta"), (".bun", "Bun"), (".deno", "Deno"), ("sdk", "Go SDKs"),
              (".local/share/fnm", "fnm"), (".juliaup", "juliaup"), (".ghcup", "GHCup"), (".dotnet", ".NET"),
              # Browsers of the test tools: their tools stop with an error instead of fetching them again (and a
              # sandbox needs their hosts allowed): never dropped by an automatic cleanup, only on request (review 2)
              (".cache/ms-playwright", "Playwright browsers"), (".cache/puppeteer", "Puppeteer browsers"),
              (".cache/Cypress", "Cypress"), (".cache/electron", "Electron"), (".cache/selenium", "Selenium"))
# Build output by the name of a folder anywhere below the HOME (a path through a precious folder excepted).
BUILD_NAMES = {"node_modules": "node_modules", "__pycache__": "Python bytecode", ".pytest_cache": "pytest cache",
               ".mypy_cache": "mypy cache", ".ruff_cache": "Ruff cache", ".tox": "tox", ".nox": "nox",
               ".next": "Next.js build", ".turbo": "Turborepo cache", ".parcel-cache": "Parcel cache",
               ".svelte-kit": "SvelteKit build"}
# Precious: what must never be removed or left out of a copy. The agents' own state holds their conversations and
# memory; the rest is configuration, logins and the shell's files.
PRECIOUS = (
    (".claude", "Claude Code: conversations, memory, settings, login"), (".claude.json", "Claude Code settings"),
    (".codex", "Codex: conversations, settings, login"), (".gemini", "Gemini CLI"), (".qwen", "Qwen Code"),
    (".hermes", "Hermes"), (".openhands", "OpenHands"), (".nanobot", "nanobot"), (".letta", "Letta"), (".pi", "Pi"), (".omp", "oh-my-pi"), (".vibe", "Mistral Vibe"), (".zcode", "ZCode"),
    (".dsh", "DSH"), (".local/share/opencode", "OpenCode: conversations (database), login"),
    (".config", "configuration and logins"), (".local/state", "state of the tools (OpenCode, Goose ...)"),
    (".local/share/goose", "Goose"), (".ssh", "SSH keys"), (".gnupg", "GnuPG keys"), (".aws", "AWS login"),
    (".kube", "Kubernetes login"), (".docker", "Docker login"), (".gitconfig", "Git settings"),
    (".git-credentials", "Git logins"), (".netrc", "logins"), (".npmrc", "npm settings and token"),
    (".pypirc", "PyPI token"), (".cargo/credentials.toml", "Cargo token"), (".cargo/config.toml", "Cargo settings"),
    (".bashrc", "shell start file"), (".bash_profile", "shell start file"), (".profile", "shell start file"),
    (".zshrc", "shell start file"), (".bash_history", "shell history"), (".zsh_history", "shell history"),
    (".sandbox-ai", "sandbox-ai's own files in the HOME"),
    # logins that lie inside a folder the tools make again: never removed with it (statedirs.clear_caches keeps them)
    (".cache/huggingface/token", "Hugging Face login"), (".cache/huggingface/stored_tokens", "Hugging Face logins"),
    (".claude.json.backup", "Claude Code settings (backup)"),
)


def normal(relative):
    """RELATIVE as a clean posix path below the HOME ("a/b"), or None for one that is empty, absolute, holds ".." or
    "." parts or a NUL byte: such a path is judged by nothing here."""
    if not isinstance(relative, str) or not relative or "\0" in relative or relative.startswith("/"):
        return None
    parts = [part for part in relative.split("/") if part != ""]
    if not parts or any(part in (".", "..") for part in parts):
        return None
    return "/".join(parts)


def inside(path, root):
    """Whether PATH is ROOT or lies below it."""
    return path == root or path.startswith(root + "/")


def entries():
    """Every named path: [(path, what, class, tier or None)], the precious ones first."""
    found = [(path, what, "precious", None) for path, what in PRECIOUS]
    found += [(path, what, CLASS_OF_TIER[CACHE], CACHE) for path, what in CACHES]
    found += [(path, what, CLASS_OF_TIER[MODELS], MODELS) for path, what in MODELS_PATHS]
    found += [(path, what, CLASS_OF_TIER[TOOLCHAIN], TOOLCHAIN) for path, what in TOOLCHAINS]
    return found


def precious(relative):
    """Why RELATIVE (a path below the HOME) must never be removed or left out, or None: it is, or lies in, one of the
    PRECIOUS paths."""
    path = normal(relative)
    if path is None:
        return None
    for root, what in PRECIOUS:
        if inside(path, root):
            return f"{what} ({root})"
    return None


def precious_inside(root):
    """The PRECIOUS paths that lie below ROOT (a path below the HOME), as paths below ROOT: what a removal of ROOT as a
    whole must leave (a login that a tool keeps in its cache folder)."""
    root = normal(root)
    if root is None:
        return []
    return [path[len(root) + 1:] for path, _ in PRECIOUS if path.startswith(root + "/")]


def regenerable(relative, tiers=None):
    """Why RELATIVE (a path below the HOME) is, or lies in, something the tools make again - "NAME (tier): ..." -, or
    None. TIERS: which tiers count (default: all of TIERS); a path inside anything precious is never regenerable."""
    path = normal(relative)
    wanted = TIERS if tiers is None else tuple(tiers)
    if path is None or precious(path):
        return None
    for root, what, _, tier in entries():
        if tier in wanted and inside(path, root):
            return f"{what} ({tier}): fetched or installed again by its tool when needed"
    if BUILD in wanted:
        for part in path.split("/"):
            if part in BUILD_NAMES:
                return f"{BUILD_NAMES[part]} ({BUILD}): made again by a build"
    return None


def classify(relative):
    """{"class", "what", "reason"} of RELATIVE: one of CLASSES. precious beats everything; then the regenerable
    tiers; what no rule names is "work" (the agent's own: never removed by a cleanup)."""
    path = normal(relative)
    if path is None:
        return {"class": "work", "what": "", "reason": "not a path below the HOME"}
    why = precious(path)
    if why:
        return {"class": "precious", "what": why, "reason": why}
    for root, what, cls, tier in entries():
        if inside(path, root):
            return {"class": cls, "what": what, "reason": regenerable(path, (tier,))}
    for part in path.split("/"):
        if part in BUILD_NAMES:
            return {"class": "build", "what": BUILD_NAMES[part], "reason": regenerable(path, (BUILD,))}
    return {"class": "work", "what": "", "reason": None}


def cache_paths(tiers=DEFAULT_TIERS):
    """The folders (below the HOME) of the TIERS ("cache", "models", "toolchain"; the build tier is by name, not a
    path), in the order they are named here."""
    found = []
    for path, _, _, tier in entries():
        if tier in tiers and path not in found:
            found.append(path)
    return tuple(found)


def skip_in_pack(tiers=DEFAULT_TIERS):
    """A function for homepack.pack(skip=...): True for the name (below the HOME) of an entry in, or the folder of, a
    path of TIERS - what a packed HOME leaves out because the tools make it again."""
    roots = [root for root in cache_paths(tiers) if not precious_inside(root)]

    def skip(name):
        return any(inside(name, root) for root in roots)
    return skip


# -- what a HOME holds, by class ------------------------------------------------------------------------------------

ITEM_KEYS = 20000   # the distinct paths breakdown keeps sizes of (more are added to their top folder)


def used(info):
    blocks = getattr(info, "st_blocks", None)
    return blocks * 512 if blocks is not None else info.st_size


def breakdown(home, top=30, seconds=120, limit=5_000_000):
    """What the HOME holds by class: {"bytes", "classes": {class: bytes}, "items": [{"path", "class", "what",
    "bytes"}] the biggest first (at most TOP; the agent's own work by its top folder), "partial"}. One walk (no
    recursion: a folder tree of any depth) that never follows a link nor leaves the file system; a named path (cache,
    model, toolchain, precious) and a build folder (node_modules ... by name, anywhere) is measured whole, any other
    folder is looked into. A file with several links is counted once. Every byte is counted once: the classes add up to
    "bytes". PARTIAL: it ran out of time or entries."""
    started, left = time.monotonic(), [limit]
    result = {"bytes": 0, "classes": {}, "items": [], "partial": False}
    try:
        info = os.lstat(home)
    except OSError:
        return result
    if not stat.S_ISDIR(info.st_mode):
        return result
    device = info.st_dev
    classes, items, meta, seen = collections.Counter(), collections.Counter(), {}, set()
    named = {root for root, _, _, _ in entries()}

    def out_of_time():
        left[0] -= 1
        if left[0] <= 0 or time.monotonic() - started > seconds:
            result["partial"] = True
            return True
        return False

    def size_of(found):
        """What a file or folder takes on disk; a file with more links counts at its first sight only."""
        if found.st_nlink > 1 and not stat.S_ISDIR(found.st_mode):
            key = (found.st_dev, found.st_ino)
            if key in seen:
                return 0
            seen.add(key)
        return used(found)

    def whole(path, first):
        """The size of PATH with all below it (links not followed, other file systems left out)."""
        total, pending = size_of(first), [path]
        while pending:
            try:
                listing = os.scandir(pending.pop())
            except OSError:
                continue
            with listing:
                for entry in listing:
                    if out_of_time():
                        return total
                    try:
                        found = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if stat.S_ISDIR(found.st_mode):
                        if found.st_dev != device:
                            continue
                        pending.append(entry.path)
                    total += size_of(found)
        return total

    def add(relative, judged, size):
        cls = judged["class"]
        classes[cls] += size
        key = (relative.split("/")[0] if cls == "work" else relative, cls)
        if key not in items and len(items) >= ITEM_KEYS:  # (a tree of thousands of node_modules: by top folder)
            key = (relative.split("/")[0], cls)
        items[key] += size
        meta[key] = judged["what"] if cls != "work" else meta.get(key, "")

    work = {"class": "work", "what": "", "reason": None}
    stack = [(str(home), "")]
    while stack and not result["partial"]:
        path, relative = stack.pop()
        try:
            listing = os.scandir(path)
        except OSError:
            continue
        with listing:
            for entry in listing:
                if out_of_time():
                    break
                child = f"{relative}/{entry.name}" if relative else entry.name
                try:
                    found = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                folder = stat.S_ISDIR(found.st_mode)
                if folder and found.st_dev != device:
                    continue
                # (a file below a folder that is "work" is "work" unless it is itself a named path or a build name)
                judged = classify(child) if folder or child in named or entry.name in BUILD_NAMES else work
                if folder and judged["class"] == "work":
                    add(child, judged, size_of(found))
                    stack.append((entry.path, child))
                elif folder:
                    add(child, judged, whole(entry.path, found))
                else:
                    add(child, judged, size_of(found))
    classes["work"] += used(info)
    result["bytes"] = sum(classes.values())
    result["classes"] = {cls: classes[cls] for cls in CLASSES if classes[cls]}
    ordered = sorted(((size, key) for key, size in items.items() if size), reverse=True)[:top]
    result["items"] = [{"path": key[0], "class": key[1], "what": meta[key], "bytes": size} for size, key in ordered]
    return result
