# Part 6 of 9 of sandbox/agent_sandbox.py: not a module. agent_sandbox.py runs it in its own namespace (run_part),
# after the part before it and before the part after it, so that the names are the ones of agent_sandbox.py.
#                                      defaults file, under --intro and --no-intro (a script's or a CI job's choice;
#                                      sandbox-ai's own tests start with =0, the intro's tests without it)


def redact_activity(a):
    """The records of this start are redacted (runtime.record_text): --redact-activity or --no-redact-activity, else
    your default redact_activity; off without either. Off, no record masks anything: the connection log, the LLM traffic,
    the MCP calls, the hooks' record, the processes and the timeline keep what the proxy adds, the start's secrets and the
    canary tokens as they were (the user, 2026-12-12). Questions, safeguard warnings and what the agent is told are
    redacted either way."""
    chosen = getattr(a, "redact_activity", None)
    if chosen is not None:
        return chosen is True
    return getattr(a, "redact_activity_default", None) is True


def answer_settings(a):
    """The proxy's keys for the answers its connection log keeps, from your defaults (response_body_limit in KiB,
    response_media, tls_debug, tcp_capture_limit in KiB): {"response_limit": bytes (RESPONSE_LIMIT, 512 KiB, without a
    valid one), "response_media": bool, "tls_debug": bool, "capture_limit": bytes of each direction of a connection
    that is no HTTP (runtime.CAPTURE_LIMIT, 256 KiB, without a valid one; 0: none)}. A change applies from the next
    start."""
    given = getattr(a, "answer_defaults", None)
    given = given if isinstance(given, dict) else {}
    kib, (low, high) = given.get("response_body_limit"), RUNTIME.RESPONSE_LIMIT_RANGE
    valid = isinstance(kib, int) and not isinstance(kib, bool) and low <= kib <= high
    capture, (least, most) = given.get("tcp_capture_limit"), RUNTIME.CAPTURE_LIMIT_RANGE
    taken = isinstance(capture, int) and not isinstance(capture, bool) and least <= capture <= most
    return {"response_limit": kib << 10 if valid else RUNTIME.RESPONSE_LIMIT,
            "response_media": given.get("response_media") is True, "tls_debug": given.get("tls_debug") is True,
            "capture_limit": capture << 10 if taken else RUNTIME.CAPTURE_LIMIT}


def intro_on(a):
    """The agent is told what its sandbox has (intro.py): an agent the sandbox runs itself (no probe, no MCP server's
    sandbox), unless --no-intro - or the environment's SANDBOX_AI_INTRO=0, or your default agent_intro false, each
    without --intro."""
    if not runs_agent(a) or a.probe or getattr(a, "mcp_socket_dir", None):
        return False
    chosen = getattr(a, "intro", None)
    if chosen is not None:
        return bool(chosen)
    if os.environ.get(INTRO_VARIABLE) in ("0", "1"):
        return os.environ[INTRO_VARIABLE] == "1"
    return getattr(a, "intro_default", None) is not False


_prompts_module = None


def load_prompts_module():
    """prompts.py (the prompt library's host side), loaded once."""
    global _prompts_module
    if _prompts_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_prompts", HERE / "prompts.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _prompts_module = module
    return _prompts_module


# Files that hold logins, tokens or keys: never an agent's instructions (their text would go to the model provider). Beyond
# check_private_location's places (user 2026-12-13: "Refuse token files too").
TOKEN_FILE = RUNTIME.LazyRegex(
    r"(?:^|/)(?:\.netrc|\.git-credentials|\.pgpass|\.npmrc|\.yarnrc(?:\.yml)?|\.pypirc|\.my\.cnf|\.s3cfg|\.vault-token|"
    r"\.env(?:\.[^/]*)?|\.docker/config\.json|\.kube/config|\.config/gh/hosts\.yml|\.config/hub|\.cargo/credentials(?:\.toml)?|"
    r"\.gem/credentials|\.config/rclone/rclone\.conf|\.terraform\.d/credentials\.tfrc\.json|\.azure/[^/]+|"
    r"\.config/gcloud/[^/]+|\.config/git/credentials|\.m2/settings(?:-security)?\.xml|\.gradle/gradle\.properties|"
    r"\.composer/auth\.json|\.config/composer/auth\.json|\.config/op/[^/]+|\.password-store/.+|\.gnupg/.+|\.ssh/.+|"
    r"\.aws/.+|auth\.json|credentials(?:\.[a-z]+)?|[^/]*\.(?:pem|key|p12|pfx|kdbx|keystore|jks|gpg|asc))$",
    re.IGNORECASE)


def instructions_given(a, user_defaults=None):
    """The instructions of this start - --instructions NAME|FILE (the command line's, the project file's, a preset's), else
    your defaults' "instructions" - as the checked entry (prompts.resolve_instructions: "name", "text", "replace",
    "source"), or None where none was given. A FILE is read here, once: a regular file, no symlink, bounded, and not in a
    private location (keys, logins: private_source). ValueError says what is wrong (an unknown name, a file that is none)."""
    value = getattr(a, "instructions", None) or (user_defaults or {}).get("instructions")
    if not value:
        return None
    prompts = load_prompts_module()
    if prompts.looks_like_file(value):
        why = private_source("--instructions", os.path.expanduser(value))
        with contextlib.suppress(OSError, RuntimeError, ValueError):
            resolved = str(Path(os.path.expanduser(value)).resolve())
            if not why and (TOKEN_FILE.search(resolved) or TOKEN_FILE.search(os.path.expanduser(value))):
                why = "it is a file of logins, tokens or keys (its text would go to the model provider)"
        if why:
            raise ValueError(f"--instructions {value} is not for an agent to be told: {why}")
    try:
        return prompts.resolve_instructions(value)
    except ValueError as exc:
        # (the ways on as fixes of the plan - the start without it, or your default taken out -, never only the command
        # to type: dead-end round R21)
        if getattr(a, "instructions", None):
            raise conflict_ways(a, f"--instructions: {exc}", ["--instructions"],
                                lacking=f"--instructions {printable(value)}: no such prompt or file") from None
        raise FIXES.Missing(f"--instructions: {exc} (your default instructions names it: sandbox-ai defaults unset "
                            "instructions)", [defaults_unset_fix("instructions", f"your default instructions "
                                                                 f"{printable(value)} names no prompt or file")]) \
            from None


def instructions_on(a):
    """The agent is told the user's instructions: an agent the sandbox runs itself (no probe, no MCP server's sandbox, no
    helper) of a start that was given some (instructions_given)."""
    return (getattr(a, "instructions_doc", None) is not None and runs_agent(a) and not a.probe
            and not getattr(a, "mcp_socket_dir", None) and not getattr(a, "helper_of", None))


def instructions_replace(a):
    """The instructions replace the agent's built-in prompt: they ask to (replace: true in the library prompt) and the agent has
    a way (prompts.REPLACE). Else they are appended (instructions_appended)."""
    return (instructions_on(a) and a.instructions_doc["replace"]
            and load_prompts_module().replace_support(a.agent)["mode"] != "none")


def instructions_appended(a):
    """The text of the instructions that go beside sandbox-ai's note (start_note), or None: they are given and do not
    replace the built-in prompt."""
    return a.instructions_doc["text"] if instructions_on(a) and not instructions_replace(a) else None


def instructions_replacement(a):
    """The text of the instructions that replace the built-in prompt (the file /sandbox/session/instructions.md, or the
    agent's own flag), or None."""
    return a.instructions_doc["text"] if instructions_replace(a) else None


def instructions_plan(a):
    """The dry run's "instructions": what the start tells the agent and where it reads it (prompts.effect); None without
    instructions."""
    if getattr(a, "instructions_doc", None) is None:
        return None
    doc = a.instructions_doc
    effect = load_prompts_module().effect(doc, a.agent, note_place(a) if a.agent in NOTE_PLACES else None)
    return {"name": doc["name"], "source": doc["source"], "replace_asked": doc["replace"], "mode": effect["mode"],
            "bytes": len(doc["text"].encode("utf-8")), "where": effect["text"], "applied": instructions_on(a)}


def instructions_notes(a):
    """[(level, text)] of what the start says about its instructions: where the agent reads them - appended beside sandbox-ai's
    note, or replacing its built-in prompt - and, where the prompt asks to replace and the agent has no way to, that they are
    appended (a "warning": what the human chose did not happen)."""
    plan = instructions_plan(a)
    if plan is None or not plan["applied"]:
        return []
    level = "warning" if plan["replace_asked"] and plan["mode"] == "appended" else "note"
    return [(level, f"instructions {plan['name']} ({plan['bytes']} bytes, from {plan['source']}): {plan['where']}")]


def check_instructions(a):
    """What an agent cannot be told as it is: DeepSeek Harness reads {{name}} in its system prompt's persona as a variable
    (no escape: a prompt that holds one fails to assemble), so instructions with {{ are refused for it."""
    doc = getattr(a, "instructions_doc", None)
    if doc is not None and a.agent == "dsh" and "{{" in doc["text"] and instructions_on(a):
        raise ValueError(f"--instructions {doc['name']}: DeepSeek Harness reads {{{{name}}}} in its system prompt as a "
                         "variable and has no way to escape it: take the double braces out of the text")


def apply_prompt_library(a, user_defaults=None):
    """The start's prompts of the library: a.instructions_doc (instructions_given: --instructions, else your default, read
    once; instructions_on() says whether this run's agent is told them) and --prompt's first prompt put in the agent's
    arguments (first_task: a.prompt_task). ValueError says what is wrong (an unknown name, a file that is none)."""
    a.instructions_doc = instructions_given(a, user_defaults)
    check_instructions(a)
    first_task(a)


def first_task(a):
    """--prompt NAME|TEXT as the agent's own arguments for its first prompt (presets.prompt_args), put in front of nothing: a
    start with agent arguments after -- keeps them (they win, said once). Sets a.prompt_task to what was resolved: {"text",
    "name" or None}; None without --prompt."""
    a.prompt_task = None
    value = getattr(a, "prompt", None)
    if value is None or getattr(a, "no_first_prompt", False):  # (a resume: the conversation goes on, no first prompt)
        return
    if not value.strip():
        raise ValueError("--prompt: an empty prompt")
    text, entry = load_prompts_module().resolve_task(value)
    a.prompt_task = {"text": text, "name": entry["name"] if entry else None}
    if a.agent_args:
        print("agent-sandbox: note: --prompt is not given to the agent: the agent arguments after -- are its own "
              "start (they win)", file=sys.stderr)
        return
    if a.probe or getattr(a, "mcp_socket_dir", None) or getattr(a, "helper_of", None) or not runs_agent(a):
        return
    a.agent_args = load_presets_module().prompt_args({"prompt": text}, a.agent)


def start_note(a):
    """What the agent reads from its start, where NOTE_PLACES says: the run's network note (network_note), the line that
    names its intro (intro.LINE) and the user's instructions where they do not replace the built-in prompt
    (instructions_appended: beside sandbox-ai's own note); None when the run has none."""
    return joined_text(network_note(a), load_intro_module().LINE if intro_on(a) else None, instructions_appended(a))


def note_path(a):
    """The file a harness that takes a file reads at its start (OpenCode, OpenCode 2, Letta Code): the notes joined
    (/sandbox/session/agent-note.md) when the run has an intro or instructions, the network note's own file when it has
    only that, None for none."""
    if intro_on(a) or instructions_appended(a):
        return load_intro_module().NOTE_PATH
    return load_vpn_module().NOTE_PATH if network_note(a) else None


def intro_plan(a):
    """The dry run's "intro": the file, its text, the line and where this agent reads it; None without (--no-intro)."""
    if not intro_on(a):
        return None
    return load_intro_module().plan(a, launcher_namespace(), note_place(a))


def note_place(a):
    """Where this run's agent reads the start's note (NOTE_PLACES), with the file a harness that takes one is given
    (note_path: the notes joined when the run has an intro)."""
    return NOTE_PLACES[a.agent].replace(load_vpn_module().NOTE_PATH, note_path(a) or load_vpn_module().NOTE_PATH)


def note_files(a):
    """{path in the session directory: content} of what the agent reads from its start: the network note's
    network.md (/sandbox/session/network.md), the intro's INTRO.md and agent-note.md (the notes joined, for a harness
    that takes a file), and for Claude Code its managed CLAUDE.md (hook_mount mounts that directory at
    /etc/claude-code)."""
    note, whole = network_note(a), start_note(a)
    files = {load_vpn_module().NOTE_FILE: note} if note else {}
    if whole and a.agent == "claude":
        files["claude-code/CLAUDE.md"] = whole
    if intro_on(a):
        intro = load_intro_module()
        files[intro.FILE] = intro.text(intro.resources(a, launcher_namespace()))
    if intro_on(a) or instructions_appended(a):
        files[load_intro_module().NOTE_FILE] = whole
    if instructions_replacement(a) and a.agent in load_prompts_module().REPLACE_FILE:
        # the text that replaces the agent's built-in prompt, for the agents that read it from a file (Claude Code and Letta
        # Code are given it as an argument, DeepSeek Harness in its patch)
        files[load_prompts_module().SESSION_FILE] = instructions_replacement(a)
    return files


def joined_text(*parts):
    """The PARTS that are not empty, one paragraph each (the loop guard's text and the network note in one place)."""
    given = [part for part in parts if part]
    return "\n\n".join([*(part.rstrip("\n") for part in given[:-1]), given[-1]]) if given else None


def host_browser(a):
    """The sandbox's xdg-open goes to your browser (as a question): in a run that asks, never behind Tor, where your
    browser would open the agent's URL from your own address."""
    return asking(a) and not tor_run(a)


def dsh_session_browser(a):
    """DeepSeek Harness' web UI opens in the session browser: a DSH start of its chat in the terminal (the web UI
    beside it) or of its web UI (dsh.py: interactive) with a browser you see (--browser, control human or both). Its
    launch URL (with its token) reaches the launcher on the sandbox's browser socket (dsh_web.py), which opens exactly
    that URL there."""
    return (a.agent == "dsh" and a.binary is None and not a.probe and not getattr(a, "helper_of", None)
            and bool(getattr(a, "browser_container", None)) and load_browser_module().human_sees(a)
            # Never Tor Browser: it reaches nothing of the pod's loopback (only Tor's SocksPort), and each URL handed
            # to it starts it anew - the sandbox's side would close your Tor Browser each time (review 2026-11-28).
            and not load_browser_module().is_tor_browser(a)
            and load_dsh_module().interactive(a.agent_args))


def dsh_web_port(a):
    """DSH's web UI's port in the sandbox (dsh.web_port): not one the firewall relays to the host (host_ports: a
    connection there would go to the host's port) nor a service's."""
    taken = set(host_ports(a)) | {int(port) for service in getattr(a, "services", None) or []
                                  for port in service.get("ports", [])}
    return load_dsh_module().web_port(taken)


def dsh_web_ui_port(a):
    """The port DSH's web UI listens on in this run (dsh_web_port) when it runs - its web profile, or the chat with
    the session browser - else None. In run.json: `sandbox-ai net allow --allow-host-port` never relays the host's
    port there (the relay would take the sandbox's 127.0.0.1:PORT from DSH)."""
    if a.agent != "dsh" or a.binary is not None or a.probe or getattr(a, "helper_of", None):
        return None
    if not (load_dsh_module().web_profile(a.agent_args or []) or dsh_session_browser(a)):
        return None
    return dsh_web_port(a)


def browser_requests(a):
    """The sandbox's browser socket (BROWSER_DIR/open.sock) is served: URLs to your browser (host_browser), or DSH's
    web UI to the session browser (dsh_session_browser)."""
    return host_browser(a) or dsh_session_browser(a)


def session_browser_opener(a):
    """approvals.browser_reply's SESSION for this run: DSH's web UI into the session browser (its VNC folder), else
    None."""
    if not dsh_session_browser(a):
        return None
    browser = load_browser_module()
    return load_dsh_module().session_opener(lambda url: browser.request_open(a.browser_vnc_dir, url),
                                            log=lambda text: LOG.info("browser", text), port=dsh_web_port(a))


def asks_nobody(a):
    """--ask allow in a run that asks: every question is answered "allow" by the launcher, at once (approvals.watch
    and serve_browser with auto). Only the launcher's own options set it: nothing in the sandbox can (no
    `sandbox-ai net` option, no control request, no file the agent reaches)."""
    return asking(a) and a.ask == "allow"


ASK_ALLOW_WARNING = (
    "warning: --ask allow: nothing is asked, every question is allowed at once (for the run): connections and "
    "lookups the options do not allow, pushes with privacy warnings, requests, MCP and tool calls an ask rule holds "
    "(writes in mode high and calls in a tainted run too), devices a rule asks about, URLs to open in your browser. "
    "Each is recorded as \"allowed automatically (--ask allow)\": sandbox-ai approvals history, the connection "
    "log, sandbox-ai logs. Still refused: what rules deny, the privacy check's blocking findings, what you blocked "
    "always; a canary's alarm still pauses the sandbox and waits for you, and so does a request the secret guard "
    "holds (a secret on its way to another host: allow where it may go beforehand with --allow-send)")


def decide_option(value):
    """--decide VALUE (CATEGORY=ask|allow|deny; pushes@HOST=... for the pushes to one host) checked, for argparse:
    its normal form, category=value."""
    category, equals, setting = str(value).partition("=")
    category, setting = category.strip().lower(), setting.strip().lower()
    bad = None
    if equals:
        try:
            kind = RUNTIME.decide_split(category)[0]
            if not RUNTIME.decide_value_ok(kind, setting):
                bad = f" ({kind} takes {', '.join(RUNTIME.decide_values(kind))})"
        except ValueError as exc:
            bad = f" ({exc})"
    if not equals or bad is not None:
        raise argparse.ArgumentTypeError(
            f"--decide takes CATEGORY=VALUE: CATEGORY one of {', '.join(RUNTIME.DECIDE_CATEGORIES)} (pushes also "
            f"pushes@HOST: the pushes to one host and the names below it, such as pushes@github.com; the URL guard's "
            f"kinds, the attack patterns and test-actions take KIND@HOST too), VALUE one "
            f"of {', '.join(RUNTIME.DECIDE_VALUES)} (young-packages, new-packages, pushes), "
            + "; ".join(f"{kind}: {', '.join(values)}" for kind, values in RUNTIME.GUARD_VALUES.items()
                        if kind not in RUNTIME.ATTACK_CATEGORIES)
            + f"; {', '.join(RUNTIME.ATTACK_CATEGORIES)}: {', '.join(RUNTIME.ATTACK_BASES)}, then optionally "
              "+except=SUBRULE[:ask] (sqli: destructive-sql; command-injection: destructive-commands) or +allow=LABEL,..."
            + f"; test-actions: all, none or ids ({', '.join(RUNTIME.TEST_ACTION_KIND)}); not {printable(value)}"
            f"{bad or ''}")
    return f"{category}={setting}"


def pentest_option(kind):
    """The argparse type of --pentest-scope, --pentest-rate or --pentest-window (KIND scope, rate, window): the value checked
    and written in its normal form - patterns separated by commas, a number, "FROM,UNTIL" - or "none"; ArgumentTypeError
    says what it takes."""
    def parse(value):
        text = str(value).strip()
        if text.lower() == "none":
            return "none"
        try:
            if kind == "scope":
                return ",".join(RUNTIME.scope_patterns(text)) or "none"
            if kind == "rate":
                rate = float(text)
                RUNTIME.profile_check({"format": RUNTIME.PROFILE_FORMAT, "version": 1, "name": "x", "decide": {}, "rate": rate})
                return f"{rate:g}"
            start, comma, end = text.partition(",")
            window = RUNTIME.profile_window({"from": start.strip() or None, "until": end.strip() or None})
            if window is None or not comma:
                raise ValueError("a window is FROM,UNTIL: date and time with a timezone, either may be left empty "
                                 "(2026-12-12T09:00:00+01:00,2026-12-14T18:00:00+01:00)")
            return f"{window.get('from', '')},{window.get('until', '')}"
        except ValueError as exc:
            raise argparse.ArgumentTypeError(f"--pentest-{kind}: {exc}") from None
    return parse


_pentest_profiles_module = None


def load_pentest_profiles_module():
    """pentest_profiles.py (the pentest profiles' host side), loaded once and handed this launcher's runtime."""
    global _pentest_profiles_module
    if _pentest_profiles_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_pentest_profiles", HERE / "pentest_profiles.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._runtime = RUNTIME  # the running one: never loaded a second time
        _pentest_profiles_module = module
    return _pentest_profiles_module


def pentest_profile_given(a, user_defaults=None):
    """The pentest profile of this start - --pentest-profile NAME (the command line's, the project file's, a preset's), else
    your defaults' "pentest_profile" - with --pentest-scope, --pentest-rate and --pentest-window laid over it: the checked
    document, or None where none was named. ValueError says what is wrong (an unknown name, an option without a profile)."""
    name = getattr(a, "pentest_profile", None) or (user_defaults or {}).get("pentest_profile")
    by_mode = "--pentest-all" in (getattr(a, "mode_options", None) or []) and \
        "pentest_all" not in (getattr(a, "mode_given", None) or [])
    if getattr(a, "pentest_all", False) and by_mode and getattr(a, "pentest_profile", None):
        pass  # (the security mode open's --pentest-all: a profile you name narrows it - yours is taken)
    elif getattr(a, "pentest_all", False):  # (--pentest-all: the profile "everything", or one named beside it that has "all")
        named = getattr(a, "pentest_profile", None)
        if named and not load_pentest_profiles_module().find(named)["profile"].get("all"):
            raise ValueError(f"--pentest-all is --pentest-profile pentest-everything: not with --pentest-profile {named}, "
                             "which keeps the proxy's restrictions (give one of them)")
        name = named or "pentest-everything"
    given = {key: getattr(a, f"pentest_{key}", None) for key in ("scope", "rate", "window")}
    if not name:
        if any(value is not None for value in given.values()):
            raise ValueError("--pentest-scope, --pentest-rate and --pentest-window go with --pentest-profile NAME")
        return None
    window = False if given["window"] is None else None if given["window"] == "none" else dict(zip(
        ("from", "until"), ((part or None) for part in given["window"].partition(",")[::2])))
    try:
        return load_pentest_profiles_module().resolve(
            name, scope=None if given["scope"] is None else "" if given["scope"] == "none" else given["scope"],
            rate=False if given["rate"] is None else None if given["rate"] == "none" else float(given["rate"]),
            window=window)
    except ValueError as exc:
        if getattr(a, "pentest_profile", None):
            raise
        # (named by no option: the start says where the name comes from, and offers to take it out there - dead-end
        # round R21)
        raise FIXES.Missing(f"{exc} - your default pentest_profile names it (sandbox-ai defaults unset "
                            "pentest_profile, or --pentest-profile NAME)",
                            [defaults_unset_fix("pentest_profile", f"your default pentest_profile {printable(name)} "
                                                "cannot be applied")]) from None


def pentest_effective(a):
    """(PROFILE, [(level, text)]) of this start: the pentest profile as the run takes it - what the administrator's policy
    holds back is left out by the start (pentest_profile_given's decisions are checked by check_policy: a refusal) - and what
    the start says about it, level "warning" or "note": a policy that approves at most once keeps the loosening of its
    decisions out (they stay as asked, one by one), a strict security mode is overridden (you chose it: said, never refused),
    and one line says what it is. Without the connection proxy it does nothing. Kept in a.pentest_done."""
    done = getattr(a, "pentest_done", None)
    if done is not None:
        return done
    profile, notes = getattr(a, "pentest_profile_doc", None), []
    if profile is not None:
        name = profile["name"]
        if not proxy_enabled(a):
            notes.append(("note", f"--pentest-profile {name} does nothing here: without the connection proxy (--no-proxy, "
                                  "--offline) nothing is judged"))
            profile = None
        else:
            decide = dict(profile["decide"])
            if getattr(a, "policy_approval_scope", "always") == "once":
                for kind in [kind for kind, value in decide.items() if RUNTIME.decide_lax(kind, value)]:
                    notes.append(("warning", f"--pentest-profile {name}: {kind}={decide.pop(kind)} is not applied: the "
                                             "administrator's policy approves at most once (max_approval_scope), so "
                                             f"{kind} stays as it is by default"))
            profile = {**profile, "decide": decide}
            if profile.get("all") and getattr(a, "policy_approval_scope", "always") == "once":
                notes.append(("warning", f"--pentest-profile {name}: --pentest-all is not applied: the administrator's "
                                         "policy approves at most once (max_approval_scope), so the proxy's restrictions "
                                         "stay"))
                profile = {key: value for key, value in profile.items() if key not in ("all", "logins")}
            mode = getattr(a, "mode", None)
            if mode in MODES.STRICT and any(RUNTIME.decide_lax(kind, value) for kind, value in decide.items()):
                notes.append(("warning", f"--pentest-profile {name} in the security mode {mode}: this run passes what that "
                                         "mode would have you answer one by one (what it refuses stays refused; every pass "
                                         "is recorded)"))
            scope = ", ".join(profile["scope"]) or "every host"
            rate = f", at most {profile['rate']:g} requests a second per host" if profile["rate"] else ""
            window = (" in the window " + " until ".join(f"{label} {profile['window'][label]}"
                                                           for label in ("from", "until") if label in profile["window"])
                      if profile["window"] else "")
            everything = (", and every restriction of the connection proxy lifted (--pentest-all: no request "
                          "filtering, each pass logged; which targets the run reaches stays as it is)"
                          if profile.get("all") else "")
            wins = "it wins over your own --decide" if everything else "your own --decide wins over it"
            notes.append(("note", f"--pentest-profile {name}: {len(decide)} decisions for {scope}{rate}{window}"
                                  f"{everything}; {wins}, and all of it can be changed while the run goes (sandbox-ai "
                                  "approvals profile RUN, sandbox-ai approvals all RUN on|off, the app's Security test "
                                  "allowances)"))
    a.pentest_done = (profile, notes)
    return a.pentest_done


def pentest_config(a):
    """proxy.json's "profile": the pentest profile the run starts with (pentest_effective), or None."""
    return pentest_effective(a)[0]


def pentest_plan(a):
    """The dry run's and the Board's view of the pentest profile: {"profile": the profile as the run takes it, "warnings":
    [text], "notes": [text]}; None where none was named."""
    profile, notes = pentest_effective(a)
    if getattr(a, "pentest_profile_doc", None) is None:
        return None
    return {"profile": profile, "warnings": [printable(text) for level, text in notes if level == "warning"],
            "notes": [printable(text) for level, text in notes if level == "note"]}


def decide_given(a, user_defaults=None):
    """({KEY: VALUE}, {KEY: where it was chosen}) of this start (KEY a kind, or pushes@HOST): your defaults.json's
    "decide" first, then
    every --decide (the command line's, the project file's, a preset's, the mode's own options), the later of one
    category winning."""
    settings, origins = {}, {}
    base = (user_defaults or {}).get("decide")
    if isinstance(base, dict):
        for category, setting in base.items():
            if RUNTIME.decide_known(category) and RUNTIME.decide_value_ok(RUNTIME.decide_split(category)[0], setting):
                settings[category], origins[category] = setting, "your defaults (decide)"
    # (the security mode's own come first - modes.defaults puts them before the start's options: open's)
    by_mode = sum(1 for token in getattr(a, "mode_options", None) or [] if str(token).startswith("--decide="))
    for index, item in enumerate(getattr(a, "decide", None) or []):
        category, _, setting = str(item).partition("=")
        if RUNTIME.decide_known(category) and RUNTIME.decide_value_ok(RUNTIME.decide_split(category)[0], setting):
            settings[category] = setting
            origins[category] = f"the security mode {a.mode}" if index < by_mode else "--decide"
    return settings, origins


GUARD_OPENS = {  # what a loosened decision of the URL guard opens, said at the start (the "*" is any other value)
    "proxy-requests": {"allow-inner": "requests that ask a server to forward them (absolute URLs, CONNECT) pass where "
                                      "the inner host is one the run may reach anyway",
                       "*": "requests that ask a server to forward them pass to any host: the proxy cannot see where "
                            "things go then (ask: each is asked about)"},
    "embedded-urls": {"allow": "URLs in a request are not looked at for the hosts named",
                      "report": "URLs to hosts the run may not reach pass, recorded",
                      "*": "a URL to a host the run may not reach is asked about"},
    "relays": {"*": "relay services (they fetch any URL for the caller) are not refused for the hosts named"},
    "exfil": {"allow-oob": "out-of-band callback services (interactsh, Burp Collaborator ...) are not refused",
              "*": "paste sites, request catchers, tunnels and the like are not refused for the hosts named: what "
                   "the agent sends there leaves the sandbox for anyone"},
    "untrusted-certs": {"allow-logins": "a server whose certificate the system does not trust is shown to programs "
                                        "with a certificate of the session CA, and the proxy adds that host's logins "
                                        "and keys for the hosts named",
                        "*": "a server whose certificate the system does not trust (self-signed, expired, another name, "
                             "a private CA) is shown to programs with a certificate of the session CA for the hosts "
                             "named: no -k needed, and nothing checks that server (ask: each is asked about)"},
    "revocation": {"*": "a certificate its CA withdrew (revoked) is not looked for at the hosts named: the CA's OCSP "
                        "responder and CRL are not asked, so such a certificate passes as any other"},
    "address-names": {"*": "any server name or Host header on the addresses named (opened by --allow-tcp and the like) "
                           "passes without a question, recorded: one address may serve many sites"},
    "parse-safety": {"*": "a request the proxy cannot read one way only (ambiguous framing, a second Host, a fragment, a "
                          "bare CR, a head over the limits, an h2c upgrade) goes to the hosts named as it came, byte for "
                          "byte, and the rest of its connection unread: the secret guard, the canaries and the push check "
                          "can no longer be sure to see it"},
    "canaries": {"*": "a canary token on its way to the hosts named, and a body the proxy cannot search for one (br, "
                      "zstd), passes and is reported, not refused (a ruleset's or the mode's own canary decision stays)"},
    **{category: {"*": text} for category, text in {
        "xss": "cross-site scripting payloads in requests are not stopped (report: recorded)",
        "sqli": "SQL injection payloads in requests are not stopped (report: recorded; +except= holds a sub-rule back)",
        "path-traversal": "path traversal payloads in requests are not stopped (report: recorded)",
        "command-injection": "command injection payloads in requests are not stopped (report: recorded; +except= holds "
                             "the destructive commands back)",
        "destructive-http": "DELETE, PUT, PATCH and WebDAV requests are not stopped (ask: each is asked about)",
        "destructive-sql": "SQL that changes or destroys data is not stopped (ask: each is asked about)"}.items()}}


def decide_notes(a):
    """[(level, text)] the start says about its decisions per kind of question (--decide), level "warning" or "note":
    a strict security mode that would ask is overridden (you chose it: said, never refused), the administrator's
    policy that approves once only holds an allow back, and what is stricter than the setting - a ruleset's or the
    mode's "deny", a guard that is off - stays stricter, said with who holds it. Sets a.decide_effective ({CATEGORY:
    VALUE} the run starts with: an allow the policy holds back is ask)."""
    settings, origins = getattr(a, "decide_settings", None) or {}, getattr(a, "decide_origins", None) or {}
    effective, notes = dict(settings), []
    a.decide_effective = effective
    chosen = {category: value for category, value in settings.items()
              if value != RUNTIME.GUARD_DEFAULTS.get(RUNTIME.decide_split(category)[0], "ask")}
    if not chosen:
        return notes
    named = {category: f"--decide {category}={value}" + (f" ({origins[category]})"
                                                          if origins.get(category) not in (None, "--decide") else "")
             for category, value in chosen.items()}
    if not proxy_enabled(a):
        return [("note", f"{', '.join(named.values())} do nothing here: without the connection proxy (--no-proxy, "
                         "--offline) nothing is asked about")]
    allows = [category for category, value in chosen.items()
              if RUNTIME.decide_split(category)[0] not in RUNTIME.ATTACK_CATEGORIES  # (nothing is looked for by default)
              and RUNTIME.decide_lax(RUNTIME.decide_split(category)[0], value)]
    if allows and getattr(a, "policy_approval_scope", "always") == "once":
        for category in allows:
            kind = RUNTIME.decide_split(category)[0]
            effective[category] = RUNTIME.GUARD_DEFAULTS.get(kind, "ask")
            notes.append(("warning", f"{named[category]} is not applied: the administrator's policy approves at most "
                                     f"once (max_approval_scope), so {kind} stay asked about one by one"))
        chosen = {category: value for category, value in chosen.items() if category not in allows}
        allows = []
    mode = getattr(a, "mode", None)
    if allows and mode in MODES.STRICT:
        notes.append(("warning", f"{' and '.join(f'--decide {c}={chosen[c]}' for c in allows)} in the security mode "
                                 f"{mode}: this run passes without a question what that mode would have you answer one "
                                 "by one (what it refuses stays refused; every pass is recorded and listed at the end)"))
    models = None
    for key, value in chosen.items():
        kind = RUNTIME.decide_split(key)[0]
        if kind == "untrusted-certs":  # (logins, keys or the model provider to an unverified server: one warning line)
            models = model_hosts(a) if models is None else models
            warned = RUNTIME.untrusted_warning(key, value, models)
            if warned:
                notes.append(("warning", f"--decide {warned}"))
                continue
        if kind in RUNTIME.GUARD_VALUES and RUNTIME.decide_lax(kind, value):
            notes.append(("note", f"{named[key]}: " + GUARD_OPENS[kind].get(value, GUARD_OPENS[kind]["*"])))
        elif kind == "test-actions":
            ids = RUNTIME.test_actions_spec(value)
            future = [item for item in ids if item in RUNTIME.TEST_ACTION_FUTURE]
            if future:
                notes.append(("note", f"{named[key]}: {', '.join(future)} - no detection yet, so nothing is held back "
                                      "or opened for it (it is known so that the settings need no change when it comes)"))
            if ids and set(ids) - set(future):
                notes.append(("note", f"{named[key]} loosens: " + ", ".join(
                    f"{item} ({RUNTIME.TEST_ACTION_KIND[item]}={RUNTIME.TEST_ACTION_VALUE[item]})"
                    for item in ids if item in RUNTIME.TEST_ACTION_KIND)
                              + ". What the target does after it got a URL leaves the target, not this sandbox: "
                                "sandbox-ai neither sees nor limits it"))
    pushing = [key for key in chosen if RUNTIME.decide_split(key)[0] == "pushes"]  # (pushes, pushes@HOST)
    packages = chosen.keys() & {"young-packages", "new-packages"}
    if packages and not package_guard(a):
        notes.append(("note", f"{', '.join(named[c] for c in sorted(packages))} do nothing: the package guard is off "
                              "(--no-package-guard)"))
    elif packages:
        held = load_packages_module().proxy_settings(load_rulesets(a), getattr(a, "mode_packages", None),
                                                     getattr(a, "mode", None), (),
                                                     getattr(a, "package_min_age_default", None),
                                                     getattr(a, "mode_packages_base", None))
        for category, key in (("young-packages", "min_age"), ("new-packages", "new_names")):
            if category not in packages:
                continue
            value, by = held.get(key), (held.get("by") or {}).get(key)
            if chosen[category] == "allow" and value == "deny":
                notes.append(("warning", f"{named[category]} does not apply: {by or 'the settings'} sets {key} to "
                                         "deny, which is stricter - those packages stay refused"))
            elif chosen[category] == "allow" and value == "report":
                notes.append(("note", f"{named[category]}: this run only records them anyway (the security mode "
                                      f"or a ruleset sets {key} to report)"))
            elif category == "young-packages" and not held.get("min_age_days"):
                notes.append(("note", f"{named[category]} has nothing to decide: there is no minimum age "
                                      "(package_min_age_days 0)"))
    if pushing and a.privacy_check == "off":
        notes.append(("note", f"{', '.join(named[key] for key in pushing)} has nothing to decide: the privacy check is "
                              "off, so no push is asked about"))
    else:
        for key in pushing:
            if chosen[key] == "allow":
                where = RUNTIME.decide_split(key)[1]
                notes.append(("note", f"--decide {key}=allow only removes the question"
                              + (f" for pushes and publishing writes to {where} and the names below it "
                                 f"(api.{where})" if where else "")
                              + ": the privacy check's blocking findings, the secret guard and the logins hold as "
                                "before"))
    return notes


def mode_quiet(a, notes):
    """NOTES ([(level, text)] of decide_notes and pentest_effective) without the notes of what the security mode open
    set itself (its decisions, its pentest profile): its own note says all of it at once (modes.open_notes); warnings
    stay."""
    if getattr(a, "mode", None) != "open":
        return list(notes)
    own = f"(the security mode {a.mode})"
    return [(level, text) for level, text in notes
            if level != "note" or not (own in text or (text.startswith("--pentest-profile ") and "(--pentest-all" in text))]


def decide_config(a):
    """proxy.json's "decide": what this run decides without a question ({KEY: allow|deny}, KEY a kind or
    pushes@HOST), and the ask of a host that takes it out of a wider allow or deny; {} if none."""
    effective = getattr(a, "decide_effective", None)
    if effective is None:
        decide_notes(a)
        effective = a.decide_effective
    config = {category: value for category, value in effective.items()
              if value in ("allow", "deny") or RUNTIME.decide_split(category)[0] in (*RUNTIME.GUARD_VALUES, "test-actions")}
    # (an ask for a host takes it out of a wider allow or deny - pushes=allow, pushes@github.com=ask: kept)
    for key, value in effective.items():
        if value == "ask" and "@" in key and RUNTIME.decide_split(key)[0] not in (*RUNTIME.GUARD_VALUES, "test-actions"):
            kind, host = RUNTIME.decide_split(key)
            if RUNTIME.decide_scope({k: v for k, v in config.items() if k != key}, kind, host)[1] != "ask":
                config[key] = value
    return config


def decide_plan(a):
    """The dry run's and the Board's view of the decisions per kind: {"settings": {CATEGORY: VALUE}, "origins":
    {CATEGORY: where}, "effective": {CATEGORY: VALUE}, "warnings": [text], "notes": [text]}; None where none was
    chosen."""
    settings = getattr(a, "decide_settings", None) or {}
    if not any(value != RUNTIME.GUARD_DEFAULTS.get(RUNTIME.decide_split(key)[0], "ask") for key, value in settings.items()):
        return None
    notes = decide_notes(a)
    return {"settings": dict(settings), "origins": dict(getattr(a, "decide_origins", None) or {}),
            "effective": dict(a.decide_effective),
            "warnings": [printable(text) for level, text in notes if level == "warning"],
            "notes": [printable(text) for level, text in notes if level == "note"]}


def ask_allow_notes(a):
    """The warnings a start with --ask allow prints (MODES.check refused it already where a floor sets a strict
    mode): what is answered, and that a strict mode's questions are answered too."""
    if a.ask != "allow" or a.probe:
        return []
    if not asking(a):
        return ["--ask allow does nothing here: without the proxy (--no-proxy, --offline) nothing is asked, so "
                "nothing the options do not allow is reached"]
    notes = [ASK_ALLOW_WARNING]
    if a.mode in MODES.STRICT:
        notes.append(f"warning: --ask allow answers the questions of the security mode {a.mode} "
                     f"({a.mode_origin}) too: you chose both, so both hold - what the mode refuses stays refused, "
                     "what it would ask about is allowed (writes to hosts other than the agent's provider, MCP and "
                     "tool calls once untrusted content entered the run)"
                     + ("; answers approve once only (the mode)" if MODES.MODES[a.mode].get("approval_scope") == "once"
                        else ""))
    return notes


def apply_remembered_approvals(a):
    """Add what was approved "always" for this project (sandbox-ai approvals) to the options; the notes."""
    approvals = load_approvals_module()
    # In a tree the agent can write (a folder you chose holds XDG_CONFIG_HOME): read like the trust store, the
    # defaults file and the kit hook approvals beside it - you decide - with a warning that the agent could have
    # approved its own wishes there. A link planted on the way stays unfollowed: not read then.
    try:
        inside = check_host_source(a, approvals.approved_file(), "Remembered approvals (XDG_CONFIG_HOME)",
                                   warn=lambda _text: None)
    except ValueError as exc:
        return [f"{exc}; not read"]
    if inside:
        warner()(f"{inside} (the agent could have approved its own wishes there for its next start)")
    # Blocked always: the supervisor refuses these at once, without a question (config.json "ask_blocked").
    a.blocked_approvals = approvals.blocked_for(Path(a.workspaces[0]).expanduser())
    # Privacy warnings allowed always (privacy:RULE@HOST): the supervisor's broker passes them without a question.
    a.privacy_allowed = approvals.privacy_for(Path(a.workspaces[0]).expanduser())
    # Pushes with privacy warnings allowed always (push:RULE@REPOSITORY): the broker passes a push to that repository
    # whose warnings are all of them without a question (a push with a new kind of warning is asked).
    a.push_allowed = approvals.push_for(Path(a.workspaces[0]).expanduser())
    remembered = approvals.approved_for(Path(a.workspaces[0]).expanduser())
    already = set(allowed_hosts(a))
    hosts = [h for h in remembered["hosts"] if h not in already]
    tcp = [t for t in remembered["tcp"] if t not in a.allow_tcp]
    # Under the administrator's ceiling, what lies outside it is not applied (it may predate the policy).
    outside = [h for h in hosts if not within_ceiling(a, host=h)]
    outside += [t for t in tcp if not within_ceiling(a, network=tcp_targets(argparse.Namespace(allow_tcp=[t]))[0][0])]
    hosts, tcp = [h for h in hosts if h not in outside], [t for t in tcp if t not in outside]
    ignored = [f"not applied, outside the administrator's policy: {', '.join(outside)}"] if outside else []
    # An agent whose telemetry is never switchable: its telemetry hosts stay closed (approved for another agent of
    # the project, they are left out here; joined to --allow-host, check_telemetry would refuse the whole start).
    agent = getattr(a, "agent", None)
    if agent in UNSWITCHABLE_TELEMETRY:
        module = load_hermes_module() if agent == "hermes" else agent_module(agent)
        telemetry = [h for h in hosts if module.telemetry_hosts_in([h])]
        hosts = [h for h in hosts if h not in telemetry]
        ignored += [f"not applied, {UNSWITCHABLE_TELEMETRY[agent]}'s telemetry (never opened): "
                    f"{', '.join(telemetry)}"] if telemetry else []
    # One approved before a --subnet that now holds it would stop every start (see check_subnets).
    own = [t for t in tcp if in_subnet(a, tcp_targets(argparse.Namespace(allow_tcp=[t]))[0][0])]
    tcp = [t for t in tcp if t not in own]
    ignored += [f"not applied, inside the sandbox's own network: {', '.join(own)}"] if own else []
    a.allow_host += hosts
    a.remembered_hosts = hosts  # resolved apart from the rest (see remembered_pins)
    a.allow_tcp += tcp
    # Approved, not chosen as an option: such addresses never get SSH (see proxy_config).
    a.approved_tcp = list(getattr(a, "approved_tcp", [])) + tcp
    if not (hosts or tcp) or a.offline:
        return ignored
    return ignored + [f"allowed because you approved them always for this project: {', '.join(hosts + tcp)} "
            f"(remove in {load_approvals_module().approved_file()})"]


AGAIN_APPROVED_ENV = "SANDBOX_AI_AGAIN_APPROVED"  # sessions.launch: the names a resume released again from approvals


def again_approved(a):
    """The names a resume released again (keep.again_at_resume: --allow-host NAME of this run alone) that came from
    an approval - the agent's name -: resolved as a remembered approval is (remembered_pins: public addresses only)
    and never followed as a name you gave (follow_config), so that a name rebound to the LAN or the metadata service
    meanwhile opens nothing there (review 2026-12-21 r4 M2). It only narrows: a name you gave yourself is left as it
    is. Read once (the variable is taken out of this process's environment)."""
    try:
        names = json.loads(os.environ.pop(AGAIN_APPROVED_ENV, "") or "[]")
    except (ValueError, RecursionError):
        return []
    allowed = set(allowed_hosts(a))
    names = [n for n in names if isinstance(n, str) and n in allowed] if isinstance(names, list) else []
    if names:
        a.remembered_hosts = list(dict.fromkeys([*(getattr(a, "remembered_hosts", None) or []), *names]))
    return names


def kept_domain_apexes(a):
    """The apexes of the domains released "always" from a question (approvals kept_domains: --allow-domain D in the
    project file): resolved as a remembered approval is (remembered_pins: public addresses only) and never followed
    as a name you gave - the agent's DNS may answer the LAN or the metadata service for D at any later start
    (review 2026-12-21 r4 M3). A domain typed at this start is the human's own and left as it is."""
    if a.offline or not getattr(a, "workspaces", None):
        return []
    try:
        kept = load_approvals_module().kept_domains_for(Path(a.workspaces[0]).expanduser())
    except (OSError, ValueError):
        return []
    typed = given_by(getattr(a, "start_tokens", None) or [])["hosts"]
    allowed = set(allowed_hosts(a))
    names = [value.removeprefix("domain:") for value in kept]
    names = [name for name in names if name in allowed and name not in typed]
    if names:
        a.remembered_hosts = list(dict.fromkeys([*(getattr(a, "remembered_hosts", None) or []), *names]))
    return names


AGAIN_WORDS_ENV = "SANDBOX_AI_AGAIN_WORDS"  # sessions.launch_env: the words a resume released again


def again_released(a):
    """The words a resume released again (keep.again_at_resume): kept as a.again_tokens, so that what the start
    reaches names their source "again" (reach), not the start's own options - they are in what the last run
    released, untick them at the next Release again (r5 M2). Read once."""
    try:
        words = json.loads(os.environ.pop(AGAIN_WORDS_ENV, "") or "[]")
    except (ValueError, RecursionError):
        words = []
    a.again_tokens = [str(word) for word in words if isinstance(word, str)] if isinstance(words, list) else []
    return a.again_tokens


def held_back_approvals(a):
    """The notes of a start whose security mode or policy approves less than "always" (a.max_approval_scope): what was
    approved always for this project is not applied there (it would be a permanent allowance in a mode that approves
    for the run at most) - said, with why and where it is, never silently (a restart "lost" them). What the human
    blocked always is applied all the same: it only refuses."""
    approvals = load_approvals_module()
    workspace = Path(a.workspaces[0]).expanduser()
    a.blocked_approvals = approvals.blocked_for(workspace)
    kept = approvals.approved_for(workspace)
    listed = kept["hosts"] + kept["tcp"]
    if not listed:
        return []
    widest = a.max_approval_scope
    words = {"once": "once", "run": "for the run"}.get(widest, widest)
    if getattr(a, "policy_approval_scope", "always") == widest != "always":
        why = f"the administrator's policy approves at most {words}"
    else:
        why = f"the security mode {getattr(a, 'mode', None)} approves at most {words}"
    shown = ", ".join(listed[:6]) + (f" and {len(listed) - 6} more" if len(listed) > 6 else "")
    return [f"not applied, {why}: {shown} (approved always for this project; they apply again in a start whose "
            f"approvals may last always - sandbox-ai approvals remembered lists them)"]


def remembered_pins(a, names, resolve):
    """({name: addresses}, notes) for NAMES remembered "always" (approved lookups, connections whose name a
    certificate proved), resolved as RESOLVE resolves --allow-host but only to what an approval may open: public
    addresses, or ones inside the administrator's allow_within. A name that does not resolve now, or only to
    other addresses (a moved service, DNS rebinding to the LAN), is left out and the notes say so: it never
    stops the start, and never opens the LAN or this host."""
    resolved, notes, failed = {}, [], {}
    try:
        resolved = resolve(list(names)) if names else {}
    except Unresolved as exc:  # each name answered by itself
        resolved, failed = exc.found, exc.failed
    except (ValueError, OSError, subprocess.SubprocessError):
        for name in names:  # one at a time: one name that no longer resolves must not take the others along
            try:
                resolved.update(resolve([name]))
            except Unresolved as exc:
                failed.update(exc.failed)
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                # The lookup itself failed (Podman, a timeout), not this name's answer: as a name of the project file
                # that did not answer, it is looked up when the agent asks - never left out of the whole run.
                lines = str(exc).splitlines()
                failed[name] = {"error": "no_answer", "text": lines[0][:300] if lines else "no answer"}
    ceiling = (getattr(a, "policy", {}) or {}).get("allow_within") is not None
    pins = {}
    later = bool(failed) and resolved_later(a)
    for name in names:
        found = resolved.get(name) or []
        kept = [address for address in found if RUNTIME.public_address(ipaddress.ip_address(address))
                or (ceiling and within_ceiling(a, network=address))]
        if not found and later and name in failed and failed[name].get("error") != "no_name":
            # Released, not pinned yet: looked up when the agent asks for it (its addresses checked then, as here).
            a.pending_hosts = sorted({*(getattr(a, "pending_hosts", None) or []), name})
            a.unresolved_hosts = {**(getattr(a, "unresolved_hosts", None) or {}), name: failed[name]}
            notes.append(f"{name} (approved always) does not resolve now ({failed[name].get('text')}): it is looked "
                         "up again when the agent asks for it")
        elif not found:
            notes.append(f"{name} (approved always) is not opened: it does not resolve now"
                         + (f" ({failed[name].get('text')})" if name in failed else ""))
        elif not kept:
            notes.append(f"{name} (approved always) is not opened: it resolves only to addresses that are not "
                         f"public ({', '.join(found)})")
        else:
            pins[name] = kept
            if len(kept) < len(found):
                notes.append(f"{name} (approved always): not opened, not public: "
                             + ", ".join(address for address in found if address not in kept))
    return pins, notes


def through_vpn(found, failed):
    """RESOLVE for names looked up through the VPN once (FOUND {name: [addresses]}, FAILED {name: {"error", "text"}} as
    the tunnel answered): a name that did not resolve is an Unresolved answer, as at a start without a VPN - the names
    approved always are then looked up when the agent asks for them (remembered_pins), never left out of the run."""
    def lookup(wanted):
        return checked_answer({name: found.get(name) or failed.get(name) or [] for name in wanted}, list(wanted),
                              "through the VPN")
    return lookup


def apply_remembered_pins(a, names, resolve):
    """The pins of the remembered NAMES (remembered_pins), with what was left out dropped from --allow-host and
    told on stderr."""
    if not names:
        return {}
    pins, notes = remembered_pins(a, names, resolve)
    pending = set(getattr(a, "pending_hosts", None) or [])
    a.allow_host = [name for name in a.allow_host if name not in names or name in pins or name in pending]
    for note in notes:
        print(f"agent-sandbox: {printable(note)}", file=sys.stderr)
    return pins


def proxy_enabled(a):
    """The connection proxy runs unless switched off or there is no network."""
    return not a.no_proxy and not a.offline


def address_by_name(a):
    """Whether a connection to an address nobody released passes for a released name it proves (ADDRESS_BY_NAME):
    --address-by-name (the project file's), else your default address_by_name, else follow."""
    value = getattr(a, "address_by_name", None)
    return value if value in ADDRESS_BY_NAME else ADDRESS_BY_NAME[0]


def privacy_writes(a):
    """Which writes the privacy check's warnings are asked about (PRIVACY_WRITES): --privacy-writes (the project
    file's, the mode's), else your default privacy_writes, else every."""
    value = getattr(a, "privacy_writes", None)
    return value if value in PRIVACY_WRITES else PRIVACY_WRITES[0]


def proxy_allow(a, hosts):
    """What the proxy may connect to: the firewall's permissions, as proxy.json's "allow"."""
    addresses = [addr for values in hosts.values() for addr in values] + host_networks(hosts)
    return {"all": a.egress_all_allow, "nets": [str(ipaddress.ip_network(n, strict=False)) for n in a.allow],
            "https": sorted({str(ipaddress.ip_network(n, strict=False)) for n in addresses}),
            "tcp": [[addr, port] for addr, port in tcp_targets(a)] + [[ns, 53] for ns in nameservers(a)],
            "loopback": host_ports(a),
            # This host's own addresses (host_hidden): "all" and "nets" do not reach them, only "tcp" (allowed_destination)
            **({"hidden": host_hidden(a)} if host_hidden(a) else {}),
            # --allow-udp: each pair on the UDP relay's loopback port the firewall redirects it to (firewall_rules)
            **({"udp": RUNTIME.udp_relay_entries(RUNTIME.udp_relay_map(udp_targets(a)))} if udp_targets(a) else {})}


HTTP_RULE = re.compile(r"(\*\.)?([a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})+) +(\*|[A-Z]{3,10}(?:,[A-Z]{3,10})*) +(/[!-~]{0,500})")


def http_rules(a):
    """[{"host", "methods", "path"}] from --allow-http: what the proxy lets through to a host that has rules."""
    rules = []
    for value in a.allow_http:
        match = HTTP_RULE.fullmatch(value.strip())
        if not match:
            raise ValueError(f"--allow-http expects 'HOST METHODS PATH', e.g. 'api.github.com GET,HEAD /repos/*': "
                             f"{printable(value)!r}")
        host = (match[1] or "") + match[2]
        if any(host_matches_any(host, value) for value in a.no_inspect):
            raise ValueError(f"--allow-http {host}: requests to a host under --no-inspect are not seen, so "
                             "rules for it cannot hold")
        rules.append({"host": host, "methods": match[3].split(","), "path": match[4]})
    return rules


def user_rules_file():
    """Your own ruleset for every start (XDG_CONFIG_HOME/sandbox-ai/rules.json), used when it exists."""
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "sandbox-ai" / RULES_NAME


BUILTIN_RULESETS = HERE / "rulesets"  # sandbox-ai's own rulesets, opt-in: --rules builtin:NAME


def builtin_ruleset_names():
    """The names of sandbox-ai's own rulesets (sandbox/rulesets/NAME.json)."""
    try:
        return sorted(path.stem for path in BUILTIN_RULESETS.glob("*.json"))
    except OSError:
        return []


def rules_file(value):
    """--rules VALUE as the file it names: builtin:NAME is sandbox-ai's own ruleset NAME (docs/guide/approvals.md, Rulesets: ready-made
    rulesets), anything else the path given."""
    text = str(value)
    if text.startswith("builtin:"):
        name = text[len("builtin:"):]
        if name not in builtin_ruleset_names():
            raise argparse.ArgumentTypeError(f"no built-in ruleset {name!r}; there are: "
                                             f"{', '.join(builtin_ruleset_names())}")
        return BUILTIN_RULESETS / f"{name}.json"
    return Path(text)


def ruleset_label(path):
    """How a --rules file is named in logs and answers: builtin:NAME for sandbox-ai's own, else --rules FILENAME."""
    path = Path(path)
    if path.parent == BUILTIN_RULESETS and path.suffix == ".json":
        return f"builtin:{path.stem}"
    return f"--rules {path.name}"


def audit_mode(source):
    """{"mode": "audit"} for an audit ruleset (it decides nothing, its verdicts are recorded), else {}: what each part
    of the rulesets handed to the proxy, the relays and the hooks keeps of it."""
    return {"mode": "audit"} if source.get("mode") == "audit" else {}


def read_ruleset(path, name):
    """The ruleset in the file PATH, checked; NAME stands for it in logs and in what the agent is told."""
    try:
        # Non-blocking: a FIFO in its place must not hang the start.
        fd = os.open(Path(path).expanduser(), os.O_RDONLY | os.O_NONBLOCK)
    except OSError as exc:
        raise ValueError(f"Rules {path}: {exc.strerror}") from None
    if not stat.S_ISREG(os.fstat(fd).st_mode):  # (before open(): of a folder's descriptor it raises IsADirectoryError)
        os.close(fd)
        raise ValueError(f"Rules {path} is not a regular file")
    with open(fd, "rb") as stream:
        data = stream.read(CONFIG_LIMIT + 1)
    if len(data) > CONFIG_LIMIT:
        raise ValueError(f"Rules {path}: larger than {CONFIG_LIMIT} bytes")
    try:
        document, duplicated = RUNTIME.Ruleset.parse_json(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"Rules {path} is not valid JSON: {exc}") from None
    if duplicated:
        raise ValueError(f"Rules {path}: a key is given twice")
    try:
        return RUNTIME.Ruleset.validated(document, f"Rules {path}")
    except RUNTIME.RuleError as exc:
        raise ValueError(str(exc)) from None


def load_rulesets(a):
    """The rulesets of this run, in order: the administrator's policy, your rules.json, each --rules file,
    --allow-http, the trusted project file's "rules", the agents' telemetry (--telemetry). Each decides on its own and the strictest decision wins
    (no ruleset can widen another); the order names who decided. Read once; a broken file stops the start."""
    if getattr(a, "rulesets", None) is not None:
        return a.rulesets
    sources = []
    policy_rules = a.policy_rules if hasattr(a, "policy_rules") else load_policy().get("rules")
    if policy_rules is not None:
        try:
            sources.append({"name": "policy", **RUNTIME.Ruleset.validated(policy_rules, f"Policy {POLICY_FILE}: rules")})
        except RUNTIME.RuleError as exc:
            raise ValueError(str(exc)) from None
    mode_rules = getattr(a, "mode_rules", None)  # the security mode's own (modes.py), right after the policy's
    if mode_rules is not None:
        sources.append({"name": f"mode {a.mode}", **RUNTIME.Ruleset.validated(mode_rules, f"mode {a.mode}")})
    files = [(user_rules_file(), RULES_NAME)] if user_rules_file().exists() else []
    files += [(path, ruleset_label(path)) for path in a.rules]
    taken = {"policy", "--allow-http", "project", *(s["name"] for s in sources)}
    for path, name in files:
        unique, number = name, 2
        while unique in taken:  # two files of one name: told apart in logs and answers
            unique, number = f"{name} ({number})", number + 1
        taken.add(unique)
        sources.append({"name": unique, **read_ruleset(path, unique)})
    if a.allow_http:
        sources.append({"name": "--allow-http", **RUNTIME.Ruleset.validated({"version": 1, "http": [
            {"id": f"allow-http-{index}", "decision": "allow", **rule} for index, rule in enumerate(http_rules(a), 1)]},
            "--allow-http")})
    document = getattr(a, "project_document", None) or {}
    if "rules" in document:
        try:
            sources.append({"name": "project", **RUNTIME.Ruleset.validated(document["rules"], "project rules")})
        except RUNTIME.RuleError as exc:
            raise ValueError(str(exc)) from None
    for name, rules in server_own_rules(a):  # a catalog entry's own rules for its tools (x64dbg's): no ruleset widens
        try:
            sources.append({"name": f"{name} (its own rules)",
                            **RUNTIME.Ruleset.validated(rules, f"MCP server {name}'s own rules")})
        except RUNTIME.RuleError as exc:
            raise ValueError(str(exc)) from None
    publish = load_publish_logins_module().rules(publish_kinds(a), publish_logins_of(a)) \
        if getattr(a, "publish", None) else None
    if publish:
        sources.append({"name": "publish", **RUNTIME.Ruleset.validated(publish, "--publish")})
    telemetry = telemetry_rules(a)  # last: it only refuses, and the others keep their places in logs and answers
    if telemetry:
        sources.append({"name": "telemetry", **RUNTIME.Ruleset.validated(telemetry, "telemetry")})
    a.rulesets = sources
    return sources


def server_own_rules(a):
    """[(NAME, ruleset)] of the MCP servers of the run A whose definition has rules of its own ("own_rules": its
    catalog entry's, signed with the catalog - x64dbg's), each naming the server as it is named here."""
    names = [name for name in dict.fromkeys(getattr(a, "mcp", None) or []) if isinstance(name, str)]
    if not names:
        return []
    mcp = load_mcp_module()
    servers = mcp.start_servers(a)
    return [(name, mcp.endpoints_module().rules_for(servers[name]["own_rules"], name)) for name in names
            if isinstance(servers.get(name), dict) and isinstance(servers[name].get("own_rules"), dict)]


def ask_timeout(a):
    """How long a request of the run A waits for the answer to its question (--ask-timeout, defaults ask_timeout)."""
    seconds = getattr(a, "ask_timeout", None)
    return seconds if isinstance(seconds, int) and not isinstance(seconds, bool) else ASK_TIMEOUT_DEFAULT


def check_rulesets(a):
    """Read the rulesets and refuse a start where they could not hold: HTTP rules without the proxy, or for a
    host whose TLS passes unopened (--no-inspect)."""
    http = [source for source in load_rulesets(a) if source["http"] or source["defaults"]["http"] != "allow"]
    if http and not proxy_enabled(a) and not a.offline:
        raise ValueError(f"The HTTP rules of {', '.join(source['name'] for source in http)} need the connection "
                         "proxy (not with --no-proxy)")
    for source in http:
        hosts = [host for rule in source["http"] for host in rule["host"]]
        hosts += ["*"] if source["defaults"]["http"] != "allow" else []
        for value in a.no_inspect:
            for host in hosts:
                if host == "*" or host_matches_any(host, value):
                    raise ValueError(f"--no-inspect {value}: the HTTP rules of {source['name']} ({host}) cannot hold "
                                     "for requests the proxy does not open")


def catalog_asks_ruleset(name, definition, a=None):
    """The ruleset that asks before each call of the tools the catalog server NAME's record names as asked first
    (DEFINITION's "source", a catalog entry id: mcp_catalog_tools.json "asks", from its tools.json "ask_tools" - a
    device changed, a message read or sent, code the agent wrote run), or None. It only asks, so no other ruleset is
    widened by it, and it holds whatever name the server was added under. They are the catalog's defaults, never a
    refusal of their own: the run A that asks nothing or runs --pentest-all has none (catalog_asks_lifted), and a tool
    your own rules allow by its name (Allow always) is not asked (human_allowed_tools)."""
    ident = definition.get("source") if isinstance(definition, dict) else None
    asked = load_mcp_budget_module().catalog_asks().get(ident) if isinstance(ident, str) else None
    if not asked or (a is not None and catalog_asks_lifted(a)):
        return None
    allowed = human_allowed_tools(a, name) if a is not None else set()
    asked = {tool: reason for tool, reason in asked.items() if tool not in allowed}
    if not asked:
        return None
    label = f"catalog ({ident})"
    rules = [{"id": f"catalog-{tool}", "server": name, "tool": tool, "decision": "ask",
              "reason": f"{reason} (asked before each call: the catalog entry {ident} says so)"}
             for tool, reason in sorted(asked.items())]
    try:
        return {"name": label, **RUNTIME.Ruleset.validated({"version": 1, "mcp": rules}, label)}
    except RUNTIME.RuleError as exc:  # a tool name the rules cannot take: nothing asked for it, said in the log
        LOG.warning("mcp", f"the catalog's questions for {printable(name)} are not taken: {printable(exc)}")
        return None


def catalog_asks_lifted(a):
    """Why the run A has none of the catalog's questions before a tool call (catalog_asks_ruleset), or None: it runs
    --pentest-all (the profile's "all": everything allowed, as the policy lets it), or it asks nothing (--ask off, the
    security mode lax, no connection proxy) - a question nobody can answer would be a refusal the human never chose
    (user policy: everything switchable, never a hard refusal). Your own ask rules hold either way."""
    try:
        profile = pentest_effective(a)[0] if getattr(a, "pentest_profile_doc", None) is not None else None
    except (AttributeError, ValueError):
        profile = None
    if isinstance(profile, dict) and profile.get("all"):
        return "--pentest-all"
    try:
        nobody = not asking(a)
    except AttributeError:  # (a part of a start's options only: it asks)
        nobody = False
    return f"--ask {getattr(a, 'ask', 'off')}" if nobody else None


def human_allowed_tools(a, name):
    """{tool} that a ruleset of the human's own (your rules.json, a --rules file, the project's) allows for MCP server
    NAME by its exact name - an "Allow always" of a catalog question is such a rule in your rules.json: that tool is not
    asked by the catalog any more. Patterns (*, lists of servers) are no word for one tool; an audit ruleset decides
    nothing."""
    try:
        sources = load_rulesets(a)
    except (AttributeError, ValueError, OSError):
        return set()
    own = {RULES_NAME, "project"} | {label for label in map(ruleset_label, getattr(a, "rules", None) or [])
                                     if not label.startswith("builtin:")}  # (sandbox-ai's own: not your word)
    found = set()
    for source in sources:
        if re.sub(r" \([0-9]+\)$", "", source["name"]) not in own or source.get("mode") == "audit":
            continue
        for rule in source["mcp"]:
            if rule.get("decision") == "allow" and not rule.get("when") and rule["server"] == [name] and \
                    len(rule["tool"]) == 1 and not any(c in rule["tool"][0] for c in "*?["):
                found.add(rule["tool"][0])
    return found


def mcp_gateway(a, name, approvals=None, definition=None):
    """The gateway configuration of MCP server NAME ({"server", "rules", "approvals"}) from this run's rulesets,
    or None when none has rules for it. APPROVALS: where the relay reads the answers to its questions. DEFINITION
    (the server's): the tools its catalog entry asks first are asked too (catalog_asks_ruleset)."""
    sources = []
    catalog = catalog_asks_ruleset(name, definition, a)
    for source in load_rulesets(a) + ([catalog] if catalog else []):
        # The rules for tainted runs hold in the run's own relay (mcp_relay_config), which knows its taint.
        rules = [rule for rule in source["mcp"]
                 if not rule.get("when") and ("*" in rule["server"] or name in rule["server"])]
        if rules or source["defaults"]["mcp"] != "allow":
            sources.append({"name": source["name"], "version": 1, **audit_mode(source),
                            "defaults": {"mcp": source["defaults"]["mcp"]}, "mcp": rules})
    if not sources:
        return None
    config = {"server": name, "rules": sources, "redact_activity": redact_activity(a)}
    held = (getattr(a, "helper_definitions", None) or {}).get(name)
    if isinstance(held, dict) and isinstance(held.get("ssh_key"), dict):
        config["ssh"] = {"key": held["ssh_key"].get("name")}  # (runtime.McpGateway: its refused calls are counted)
    if approvals and RUNTIME.Ruleset(sources).mcp_asks():
        config["approvals"] = str(approvals)
        config["timeout"] = ask_timeout(a)  # (its own questions wait as long as the run's)
    return config


def host_matches_any(host, pattern):
    """HOST (a name or *.DOMAIN) and PATTERN (the same) can name the same server."""
    host, pattern = host.lower(), pattern.lower()
    bare = lambda value: value[2:] if value.startswith("*.") else value  # noqa: E731
    return host == pattern or bare(host).endswith("." + bare(pattern)) or bare(pattern).endswith("." + bare(host)) \
        or bare(host) == bare(pattern)


GUARD_LISTS = {"relays": "relay_hosts.json", "exfil": "exfil_hosts.json",
               "kinds": "host_kinds.json"}  # sandbox/NAME: the URL guard's data files (kinds: labels only, decide nothing)
_guard_lists = {}


def guard_list(kind):
    """The entries of the URL guard's list KIND (relays: sandbox/relay_hosts.json, exfil: sandbox/exfil_hosts.json, kinds:
    sandbox/host_kinds.json), as runtime.guard_entries checks them; ValueError names a damaged file (a start never goes
    on without its list)."""
    if kind not in _guard_lists:
        path = HERE / GUARD_LISTS[kind]
        try:
            document = json.loads(path.read_text())
            _guard_lists[kind] = RUNTIME.guard_entries(
                document["entries"], RUNTIME.KIND_CATEGORIES if kind == "kinds" else RUNTIME.EXFIL_CATEGORIES)
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            raise ValueError(f"{path}: {exc}") from None
    return _guard_lists[kind]


def kind_entries():
    """guard_list("kinds") for the proxy's configuration - a label file is decoration: a damaged one is said once and the
    run goes on without labels (as the proxy and runtime.host_kind do); the guard's own lists still stop a start."""
    try:
        return guard_list("kinds")
    except ValueError as exc:
        warner()(Problem(f"the labels of hosts are not used, the run goes on without them: {exc}"))
        return []


def url_guard_config(a, hosts):
    """proxy.json's "url_guard" (runtime.ProxyServer.guard_settings): the relay and exfiltration lists, the names this
    run may reach (for the URLs it finds in a request: "a host the run may reach anyway"), and whether the security mode
    blocks an embedded URL to another host instead of asking. "kinds" (sandbox/host_kinds.json) is no list of the guard:
    what a host is, said beside a refusal in the log; no decision reads it."""
    names = sorted({*hosts, *(host for host in a.allow_host if not host.startswith("*."))})
    return {"relays": guard_list("relays"), "exfil": guard_list("exfil"), "kinds": kind_entries(), "names": names,
            "wildcards": host_wildcards(a), "strict": getattr(a, "mode", None) in MODES.STRICT,
            "forbid": list((getattr(a, "policy", None) or {}).get("forbid_decide", []))}  # (said in a refusal)


def proxy_config(a, hosts, log_name):
    """proxy.json: allow-list, hosts that stay unopened, SSH policy, body limit."""
    privacy = load_privacy_module()
    public_git = sorted({addr for name, values in hosts.items() for addr in values
                         if any(name == h or name.endswith("." + h) for h in privacy.PUBLIC_GIT_HOSTS)})
    explicit = [str(ipaddress.ip_network(n, strict=False)) for n in a.allow]
    # --allow-tcp IP:PORT gives SSH to that port only; what was merely approved "always" gets none.
    approved_targets = set(tcp_targets(argparse.Namespace(allow_tcp=getattr(a, "approved_tcp", []))))
    explicit_tcp = [[addr, port] for addr, port in tcp_targets(a) if (addr, port) not in approved_targets]
    return with_pentest_targets({"port": PROXY_PORT, "log": log_name, "body_limit": PROXY_BODY_LIMIT,
            "ask_timeout": ask_timeout(a),  # a request waits this long for the supervisor's answer (and a little more)
            # the LLM traffic log (--llm-traffic): what it records (None: nothing), how much of one request
            "traffic": llm_traffic_config(a),
            # What the model requests cost and the budgets that stop the run (sandbox-ai spend).
            "spend": spend_config(a),
            "no_inspect": [value.lower() for value in a.no_inspect], "allow": proxy_allow(a, hosts),
            # dial first (runtime.SynProbe): the firewall's SYN gate holds a connection to an address range or an
            # address and port until the proxy dialed it itself, so the client gets the destination's own answer
            **({"dial_first": True} if (syn_gate(a, log_name) or {}).get("dial_first") else {}),
            # HTTP/3 through the proxy's gateway (runtime_18_quic.py, stage 2): its UDP port, where the parts are
            **({"quic": {"port": RUNTIME.QUIC_PORT}} if quic_folder(a) else {}),
            # --upstream-ca, your defaults' upstream_ca: {HOST: the CA's certificates}, checked in addition to the system's
            **({"upstream_ca": upstream_ca_given(a)[0]} if upstream_ca_given(a)[0] else {}),
            "ssh": {"block": a.privacy_check != "off", "allowed": explicit, "allowed_tcp": explicit_tcp,
                    "public_git": public_git, "public_names": sorted(privacy.PUBLIC_GIT_HOSTS)},
            "push_check": a.privacy_check != "off",
            # which writes the publish check asks about warnings in (runtime.publish_request): every, publish
            "privacy_writes": privacy_writes(a),
            # an address released because its name is (runtime.NameRelease): follow, verified or ask
            "address_by_name": address_by_name(a),
            # a new name on an address you opened is asked about (runtime.ProxyServer.name_gate) - not with --ask allow
            # (nothing is asked then: it is recorded) nor --ask off
            "ask_names": asking(a) and not asks_nobody(a),
            # Tor Browser (--browser torbrowser): its connections pass this proxy by; the log says so once.
            **({"tor_browser": {"socks_port": load_vpn_module().runtime().TOR_BROWSER_SOCKS_PORT}}
               if getattr(a, "browser", None) == "torbrowser" else {}),
            "debug": a.log_debug,
            # binary answers by their digest and first bytes (runtime.binary_answer, "text"), or "all": up to the limit
            "connection_bodies": getattr(a, "connection_bodies", None) or "all",
            # the answers the log keeps: the size of a body, images and video or not, the TLS proxy's debug record, the
            # bytes kept of a connection that is no HTTP (runtime_16_tcp_capture: written to its capture file)
            **answer_settings(a),
            **({"capture_file": RUNTIME.capture_name(log_name)}
               if answer_settings(a)["capture_limit"] and RUNTIME.capture_name(log_name) else {}),
            # the records redacted (runtime.record_text, record_headers, llm_redacted), or as the agent sent them
            "redact_activity": redact_activity(a),
            # The agent's own provider: never a source of untrusted content, never held by a rule for tainted runs.
            "providers": provider_hosts(a),
            # claude.ai's connectors: their MCP proxy refused by name while they are off (security review G-05)
            "claude_connectors": claude_connectors_proxy(a),
            # --token-proxy: the tokens live here, in the proxy's directory, which the agent cannot read.
            # sandbox-ai git-logins: the same, for every run with the proxy; the start's options win for their server.
            "git_tokens": [{"host": credential["host"], "port": credential["port"], "user": credential["user"],
                            "loopback": credential["loopback"], "token": token}
                           for credential, token in proxied_git_tokens(a)],
            # --llm: the endpoint's key and header secrets, added on the wire; its own CA.
            # OpenCode's session title: the name this start runs under (sandbox-ai list), never the model's answer.
            # ARTEX (--artex): its own placeholder beside the agent's, and its user (no credential of the agent's).
            "llm": ((load_artex_module().proxy_llm_entries if getattr(a, "artex_container", None) else lambda a, e: e)(
                a, load_llm_module().proxy_entry(a, title=run_name(a))) if a.llm else []),
            **({"artex": load_artex_module().proxy_config(a)} if getattr(a, "artex_container", None) else {}),
            # --api-key: the keys, added on the wire in place of the agent's placeholder.
            "api_keys": (api_key_entries(a) if a.api_key else [])
            # --auth-setup-token: Claude Code's setup token, for api.anthropic.com (claude_token.py)
            + load_claude_token_module().start_keys(a)
            + (load_publish_logins_module().proxy_entries(publish_kinds(a), load_secret_store_module().get,
                                                          publish_logins_of(a))
               if getattr(a, "publish", None) else []),
            # Rules of a host also hold for its pinned addresses: a request to the bare IP is no way around them.
            "http_rules": [{**rule, "addresses": sorted({addr for name, values in {**hosts, **getattr(a, "llm_pins", {})}.items()
                                                         for addr in values if host_matches_any(name, rule["host"])})}
                           for rule in http_rules(a)],
            # --canaries: the tokens of the run's decoy files in every form the proxy looks for (canary.py)
            **({"canary": a.canary_plan.proxy_entry()} if getattr(a, "canary_plan", None) else {}),
            # The package guard: what it decides for downloads from npm, PyPI, crates.io and Go's module proxy.
            **({"packages": {**package_guard_config(a), **package_guard_copy_state()}} if package_guard(a) else {}),
            # The decisions per kind of question (--decide): what the run passes or refuses without a question.
            **({"decide": decide_config(a)} if decide_config(a) else {}),
            # The pentest profile (--pentest-profile): decisions, scope, rate limit and window the proxy reads under them.
            **({"profile": pentest_config(a)} if pentest_config(a) else {}),
            # The URL guard: the relay and exfiltration lists, the names the run may reach, whether the mode blocks.
            "url_guard": url_guard_config(a, hosts),
            # The human's DNS blocklists: a name or address on one is refused before anything is asked.
            **({"dns_lists": dns_lists_plan(a)["settings"]} if dns_lists_plan(a)["settings"] else {}),
            # The secret guard: the secrets this run is handed, in every form a request may carry them, the token
            # shapes, and what a finding on its way to another host does.
            **({"secrets": secret_guard_config(a)} if secret_guard(a) else {}),
            **proxy_rules(a, hosts)}, a)


def with_pentest_targets(config, a):
    """CONFIG (proxy_config's) with "pentest_targets": the run's own targets (runtime.pentest_targets: --allow-tcp,
    --allow-net, --allow-domain), not the model provider, an --llm server or a host the proxy holds a key or a login for
    - the scope `approvals all RUN on` takes when none is given (review of ARTEX r5)."""
    protected = [*config.get("providers", []),
                 *[value for entry in config.get("llm") or [] for value in [entry.get("host"), *(entry.get("addresses") or [])]],
                 *[entry.get("host") for entry in [*config.get("api_keys", []), *config.get("git_tokens", [])]],
                 *[address for name, values in (getattr(a, "llm_pins", None) or {}).items()
                   if name not in (getattr(a, "follow_pins", None) or {}) for address in values]]
    # (--allow-tcp NAME:PORT: the name a target too, beside its addresses - pinned with --llm's, never protected)
    return {**config, "pentest_targets": RUNTIME.pentest_targets(
        [*tcp_targets(a), *(getattr(a, "allow_tcp_names", None) or [])], getattr(a, "allow", None) or [],
        getattr(a, "allow_domain", None) or [],
        [host for host in protected if isinstance(host, str)])}


_packages_module = None


def load_packages_module():
    """packages.py (the package guard's host side), loaded once and handed this launcher's runtime."""
    global _packages_module
    if _packages_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_packages", HERE / "packages.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._modules["runtime"] = RUNTIME  # the running one: never loaded a second time (40 ms of a start)
        _packages_module = module
    return _packages_module


def package_guard(a):
    """The package guard runs in this start: wherever the connection proxy does, unless --no-package-guard."""
    return proxy_enabled(a) and not getattr(a, "no_package_guard", False)


def package_allowed(a):
    """The packages this run's guard passes without a question: --allow-package and what `sandbox-ai packages allow`
    keeps for the project (the first workspace), each in its normal form. ValueError names an entry that is none."""
    packages = load_packages_module()
    try:
        given = [packages.spec_text(spec) for spec in getattr(a, "allow_package", None) or []]
    except ValueError as exc:
        raise ValueError(f"--allow-package {exc}") from None
    kept = []
    if getattr(a, "workspaces", None) and packages.allow_file().exists():
        # In a tree the agent can write (a folder you chose holds XDG_CONFIG_HOME): read, as the remembered approvals
        # beside it are - you decide - with a warning that the agent could have allowed its own packages there. A
        # link planted on the way is not followed: not read then.
        try:
            inside = check_host_source(a, packages.allow_file(), "The packages allow-list (XDG_CONFIG_HOME)",
                                       warn=lambda _text: None)
        except ValueError as exc:
            warner()(Problem(f"{exc}; not read"))
            return list(dict.fromkeys(given))
        if inside:
            warner()(f"{inside} (the agent could have allowed its own packages there for its next start)")
        kept = packages.allowed_for(Path(a.workspaces[0]).expanduser())
    return list(dict.fromkeys([*given, *kept]))


def package_registries_given(a):
    """{"host[/prefix]": ecosystem}: the mirrors and registries of your own this start names for the package guard -
    package_registries of your defaults.json, then every --package-registry HOST[/PREFIX]=ECOSYSTEM (the command
    line's, the project file's, a preset's), the later of one place winning. ValueError names an entry that is none."""
    found = {}
    base = getattr(a, "package_registries_default", None)
    if base:
        try:
            found.update(RUNTIME.package_registries(base))
        except ValueError as exc:
            raise ValueError(f"package_registries of your defaults: {exc}") from None
    try:
        found.update(RUNTIME.package_registries(list(getattr(a, "package_registry", None) or [])))
    except ValueError as exc:
        raise ValueError(f"--package-registry {exc}") from None
    for where, ecosystem in found.items():
        known = RUNTIME.package_registry_known(where)
        if known and known[1] != ecosystem:
            # (the guard reads it as what it is whatever a start says: said here, not left to be found out)
            raise ValueError(f"--package-registry {where}={ecosystem}: {known[0]} is a registry the package guard "
                             f"knows as {known[1]}'s, and stays that")
    if len(found) > RUNTIME.PACKAGE_REGISTRY_ITEMS:
        raise ValueError(f"--package-registry: at most {RUNTIME.PACKAGE_REGISTRY_ITEMS} package registries in a start")
    return found


def package_guard_config(a):
    """proxy.json's "packages" (runtime.PackageGuard): the guard's decisions - the defaults (the minimum age your
    defaults.json sets: package_min_age_days), the security mode's and every ruleset's "packages" section, the
    strictest of each (packages.proxy_settings) - the allow-list, and the registries of your own
    (package_registries_given: "registries")."""
    settings = load_packages_module().proxy_settings(load_rulesets(a), getattr(a, "mode_packages", None),
                                                     getattr(a, "mode", None), package_allowed(a),
                                                     getattr(a, "package_min_age_default", None),
                                                     getattr(a, "mode_packages_base", None))
    registries = package_registries_given(a)
    return {**settings, **({"registries": registries} if registries else {})}


_secret_guard_module = None


def load_secret_guard_module():
    """secret_guard.py (the secret guard's host side), loaded once and handed this launcher's runtime."""
    global _secret_guard_module
    if _secret_guard_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_secret_guard", HERE / "secret_guard.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._modules["runtime"] = RUNTIME  # the running one: never loaded a second time
        module._provided["privacy"] = load_privacy_module  # (privacy.py: the one instance of this process, too)
        _secret_guard_module = module
    return _secret_guard_module


def secret_guard(a):
    """The secret guard runs in this start: wherever the connection proxy does."""
    return proxy_enabled(a)


def secret_guard_values(a, read=True):
    """([value], [note]) for this run's secret guard: every secret the run is handed in plain text, as
    secret_guard.value_entry has it ({"id", "label", "value", "hosts"}) - --secret-env; --env variables whose name
    says secret or whose value has a token's shape; the Git tokens that enter the sandbox (--git-token-env, -file,
    -secret and --git-credentials without --token-proxy), each given for its server; the secret variables of the
    start's MCP image servers. Read once per start; the values are never printed, and the notes name none.
    READ false (the dry run): what would be registered, by name alone - {"id", "label", "hosts"} without a value.
    No secret is read for it: no keyring is asked, and a secret that is not kept fails nothing there."""
    cached = getattr(a, "_secret_guard_values", None) or {}
    if read in cached:
        return cached[read]
    guard = load_secret_guard_module()
    found, notes, taken = [], [], set()

    def add(ident, label, value, hosts=()):
        if ident in taken:
            return
        if not read:
            taken.add(ident)
            found.append({"id": ident, "label": label, "hosts": list(dict.fromkeys(hosts))})
            return
        entry = guard.value_entry(ident, label, value, hosts)
        if entry is not None:
            taken.add(ident)
            found.append(entry)
        elif isinstance(value, str) and value.strip():
            size = f"fewer than {guard.VALUE_MIN}" if len(value.strip()) < guard.VALUE_MIN else \
                f"more than {guard.VALUE_MAX}"
            notes.append(f"note: the secret guard does not look for {label}: a value of {size} characters is not "
                         "told from ordinary traffic")
    given = secret_environment(a) if read else {value.partition("=")[0]: None for value in a.secret_env}
    for name, value in given.items():
        add(f"env:{name}", f"the value of {name} (--secret-env)", value, guard.env_hosts(name))
    for name in a.env:
        value = os.environ.get(name)  # (your environment, not the secret store: read for the dry run too)
        if isinstance(value, str) and (guard.secret_name(name) or guard.shape_of(value)):
            add(f"env:{name}", f"the value of {name} (--env)", value, guard.env_hosts(name))
    if not a.token_proxy:
        tokens = git_tokens(a) if read else \
            [(git_token_credential(value, kind), None) for kind, value in git_token_values(a)] + \
            [(credential, None) for credential, _ in git_credentials_file(a)[0]]
        for credential, token in tokens:
            option = next((f"--git-token-{kind}" for kind in ("env", "file", "secret") if kind in credential),
                          "--git-credentials")
            add(f"git-token:{credential['host']}", f"the Git token for {credential['host']} ({option})", token,
                guard.server_hosts(credential["host"]))
    if getattr(a, "mcp", None) and not (a.probe or a.mcp_socket_dir):
        # An image server's variables stay in its own sandbox; what it hands the agent of them is the agent's then.
        try:
            mcp = load_mcp_module()
            servers = mcp.start_servers(a)
            for name in dict.fromkeys(a.mcp):
                definition = mcp.start_definition(name, a, servers)[1]
                if isinstance(definition.get("remote"), dict):  # (a remote server's login: the relay sends its
                    # tokens to that server alone - one that turns up in the sandbox is a leak, held as any secret)
                    record = mcp.remote_module().oauth_module().load(name) if read and \
                        mcp.remote_module().needs_login(definition) else None
                    for kind in ("access_token", "refresh_token"):
                        if (record and record.get(kind)) or (not read and mcp.remote_module().needs_login(definition)):
                            add(f"mcp:{name}:{kind}", f"the OAuth {kind.replace('_', ' ')} of MCP server {name}",
                                record[kind] if record else None)
                    if mcp.remote_module().needs_key(definition):  # (its API key, held the same way)
                        key = mcp.remote_module().key_value(name) if read else None
                        if key or not read:
                            add(f"mcp:{name}:api_key", f"the API key of MCP server {name}", key)
                    continue
                if "image" not in definition and "rootfs" not in definition:
                    continue
                secret = set(definition.get("env_secrets") or {}) | {
                    variable for variable in [*definition.get("env", []), *definition.get("env_optional", [])]
                    if guard.secret_name(variable) or variable not in os.environ}
                values = mcp.run_variables(name, definition)[0] if secret and read else dict.fromkeys(secret)
                for variable in sorted(secret & set(values)):
                    add(f"mcp:{name}:{variable}", f"the value of {variable} (MCP server {name})", values[variable])
                token_name = definition.get("endpoint_token")  # the relay sends it to the endpoint; never the agent
                if token_name:
                    token = mcp.secret_value(token_name) if read else None
                    add(f"mcp:{name}:token", f"the token of MCP server {name} ({token_name})", token)
        except Exception as exc:  # noqa: BLE001 - the start's own checks say what is wrong with a server; the guard
            # goes on with what it knows, and says that it does not know these
            notes.append(f"note: the secret guard does not know the variables of this start's MCP servers: "
                         f"{printable(str(exc))[:200]}")
    for entry in found if read else ():
        LOG.secret(entry["value"])
    a._secret_guard_values = {**cached, read: (found[:guard.VALUES_LIMIT], notes)}
    return a._secret_guard_values[read]


def secret_guard_allowed(a):
    """What this run's guard lets pass: --allow-send and what `sandbox-ai secret-guard allow` keeps for the project
    (the first workspace), each WHAT@HOST in its normal form. ValueError names an entry that is none."""
    guard = load_secret_guard_module()
    try:
        given = [guard.spec_text(spec) for spec in getattr(a, "allow_send", None) or []]
    except ValueError as exc:
        raise ValueError(f"--allow-send {exc}") from None
    kept = []
    if getattr(a, "workspaces", None) and guard.allow_file().exists():
        # In a tree the agent can write (a folder you chose holds XDG_CONFIG_HOME): read, as the remembered approvals
        # beside it are - you decide - with a warning that the agent could have allowed its own secrets there. A link
        # planted on the way is not followed: not read then.
        try:
            inside = check_host_source(a, guard.allow_file(), "The secret guard's allow-list (XDG_CONFIG_HOME)",
                                       warn=lambda _text: None)
        except ValueError as exc:
            warner()(Problem(f"{exc}; not read"))
            return list(dict.fromkeys(given))
        if inside:
            warner()(f"{inside} (the agent could have allowed a secret's way out there for its next start)")
        kept = guard.allowed_for(Path(a.workspaces[0]).expanduser())
    return list(dict.fromkeys([*given, *kept]))


def secret_guard_config(a):
    """proxy.json's "secrets" (runtime.SecretGuard): the guard's decisions - the defaults, the security mode's and
    every ruleset's "secrets" section, the strictest of each (secret_guard.proxy_settings) -, the run's secrets in
    every form a request may carry them, the token shapes, the allow-list and the run's model providers."""
    return load_secret_guard_module().proxy_settings(
        secret_guard_values(a)[0], load_rulesets(a), secret_guard_allowed(a), provider_hosts(a),
        getattr(a, "mode_secrets", None), getattr(a, "mode", None))


def secret_guard_plan(a):
    """The dry run's "secret_guard": what the guard decides, which values it would know (their ids and labels, by the
    options alone: no secret is read for a dry run, never a value or a form of one), how many shapes (`sandbox-ai
    secret-guard` names them), and what is allowed; None without the guard."""
    if not secret_guard(a):
        return None
    config = load_secret_guard_module().proxy_settings(
        [], load_rulesets(a), secret_guard_allowed(a), provider_hosts(a), getattr(a, "mode_secrets", None),
        getattr(a, "mode", None))
    return {"on_send": config["on_send"], "on_shape": config["on_shape"], "by": config["by"],
            "values": secret_guard_values(a, read=False)[0], "shapes": len(config["shapes"]),
            "allow": config["allow"]}


def secret_guard_notes(a):
    """What the start says about the secret guard: a secret it cannot look for (too short), and where it sees
    nothing of a run that was handed secrets - a host whose TLS passes unopened (--no-inspect)."""
    if not secret_guard(a):
        return []
    values, notes = secret_guard_values(a)
    if values and a.no_inspect:
        notes = [*notes, f"note: the secret guard does not see requests to {', '.join(a.no_inspect)}: their TLS "
                         "passes unopened (--no-inspect)"]
    return notes


def upstream_ca_paths(a, user_defaults=None):
    """[path] of the CA files this start reads (--upstream-ca HOST=FILE, your defaults' upstream_ca), as they were given."""
    base = user_defaults if user_defaults is not None else getattr(a, "upstream_ca_default_doc", None) or {}
    paths = [path for path in (base.get("upstream_ca") or {}).values() if isinstance(path, str)] \
        if isinstance(base.get("upstream_ca"), dict) else []
    for value in getattr(a, "upstream_ca", None) or []:
        with contextlib.suppress(ValueError):
            paths.append(RUNTIME.upstream_ca_item(value)[1])
    return [Path(os.path.normpath(Path(path).expanduser().absolute())) for path in paths]


def upstream_ca_given(a, user_defaults=None):
    """({HOST: PEM}, {HOST: where it was given}) of this start: your defaults' "upstream_ca" ({HOST: FILE}) first, then every
    --upstream-ca HOST=FILE (the command line's, the project file's, a preset's), the later of one host winning. The files
    are read here, on the host (ValueError says which could not be): the proxy gets the certificates, nothing else."""
    found, origins = {}, {}
    base = (user_defaults if user_defaults is not None else getattr(a, "upstream_ca_default_doc", None) or {})
    for host, path in (base.get("upstream_ca") or {}).items() if isinstance(base.get("upstream_ca"), dict) else ():
        found[RUNTIME.tls_host(host, "upstream_ca")] = RUNTIME.read_upstream_ca(path)
        origins[RUNTIME.tls_host(host, "upstream_ca")] = "your defaults (upstream_ca)"
    for value in getattr(a, "upstream_ca", None) or []:
        host, path = RUNTIME.upstream_ca_item(value)
        found[host], origins[host] = RUNTIME.read_upstream_ca(path), option_origin(a, "--upstream-ca") or "--upstream-ca"
    return found, origins


def no_inspect_notes(a):
    """What the start says of hosts whose TLS passes unopened (--no-inspect): the proxy holds such a connection to
    the name the program gives (SNI, proven by that host's certificate), but cannot see the request inside, and a
    front end that serves other sites too (a CDN) routes it by the Host the request names - any of its sites."""
    if not a.no_inspect or not proxy_enabled(a):
        return []
    return [f"note: --no-inspect {', '.join(a.no_inspect)}: TLS passes unopened - nothing the proxy checks (rules, the "
            "push check, its guards, canaries) sees what goes there, and a front end that serves other sites too (a CDN) can carry the "
            "connection on to any of them: only the name the program gives is checked"]


def package_guard_copy_state():
    """proxy.json's "packages"."copy": what this start found of the copy of the known malicious packages it mounts -
    the SHA-256 of its manifest and, where `packages status` calls it damaged (a list or the signature changed after
    the sync), that problem. The proxy cannot check a signature in the sandbox: with this it says of a changed copy
    what status says (runtime.open_package_lists; review 3, B10). {} without a copy."""
    packages = load_packages_module()
    directory = packages.mount_dir()
    if directory is None:
        return {}
    try:
        digest = hashlib.sha256((directory / packages.MANIFEST).read_bytes()[:packages.MANIFEST_LIMIT]).hexdigest()
    except OSError:
        return {}
    problem = packages.status().get("problem")
    return {"copy": {"manifest_sha256": digest, **({"problem": printable(str(problem))[:300]} if problem else {})}}


def package_guard_mount(a):
    """The folder with the copy of the known malicious packages, for the proxy's mount (PACKAGES_DIR), or None:
    no guard in this start, or no copy on this machine."""
    return load_packages_module().mount_dir() if package_guard(a) else None


def package_guard_hosts(a):
    """{host: ecosystem} of every registry the package guard of this start knows: the public ones, their common
    mirrors and those the start names (a host that serves several ecosystems below prefixes: the first)."""
    return RUNTIME.package_registry_hosts(package_registries_given(a))


PACKAGE_COPY_QUESTION = None  # the tests' answer to package_guard_copy's question (text -> bool)


def package_guard_copy(a, out=None):
    """The start's own repair of the copy of the known malicious packages, before the proxy mounts it: where there
    is none on this machine, or the one here is damaged (changed after its sync), the signed copy is fetched now
    (packages.ensure: a few MiB, verified against the release keys; with packages_sync off you are asked once, on a
    terminal) - no command to run first. Only where the guard runs and a registry is open to this run; never in a
    dry run. The copy is the host's: inside a tree the agent can change (XDG_DATA_HOME in a workspace) that is said,
    and a link planted on the way to it is not followed (no copy is fetched or mounted over it then: ValueError).
    Returns packages.status() after it, None where nothing was looked at."""
    out = out or (lambda line: print(f"agent-sandbox: {printable(line)}", file=sys.stderr))
    if not package_guard(a) or getattr(a, "probe", False) or getattr(a, "dry_run", False):
        return None
    opened = set(allowed_hosts(a))
    if not (a.egress_all_allow or any(host in opened for host in package_guard_hosts(a))):
        return None
    packages = load_packages_module()
    inside = check_host_source(a, packages.data_dir(), "The copy of the known malicious packages (XDG_DATA_HOME)",
                               warn=lambda _text: None)
    if inside:
        # (always said: a guard the agent can weaken is a problem, not a risk you chose by name - quiet-on-success)
        warner()(Problem(f"{inside} (the agent could change what the package guard looks up for its next start)"))

    def ask(text):
        if PACKAGE_COPY_QUESTION is not None:
            return bool(PACKAGE_COPY_QUESTION(text))
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            return False
        try:
            return input(f"agent-sandbox: {printable(text)} [Y/n] ").strip().lower() in ("", "y", "yes", "j", "ja")
        except EOFError:
            return False
    return packages.ensure(out=lambda line: out(line[len("sandbox-ai: "):] if line.startswith("sandbox-ai: ") else line),
                           ask=ask)


def package_guard_notes(a):
    """What the start says about the package guard, where a package registry is open to this run: there is no copy
    of the known malicious packages (after package_guard_copy's try to fetch it), a damaged or an old one, one
    without the lists of some ecosystems, or a registry's TLS passes unopened (--no-inspect), where the guard sees
    nothing. Never silent about downloads that are not looked up."""
    if not package_guard(a):
        return []
    hosts = package_guard_hosts(a)
    opened = set(allowed_hosts(a))
    reachable = a.egress_all_allow or any(host in opened for host in hosts)
    if not reachable:
        return []
    notes = []
    packages = load_packages_module()
    info = packages.status()
    if not info["present"]:
        notes.append("note: the package guard has no copy of the known malicious packages on this machine: downloads "
                     "of this run are NOT looked up in them (it checks release age and new names only); "
                     + packages.no_copy_hint(info))
    elif info["stale"] or info["problem"]:
        notes.append(f"note: the package guard's copy of the known malicious packages is "
                     + (f"damaged ({info['problem']}): downloads of this run are NOT looked up in what is damaged"
                        if info["problem"] else f"{info['age_days']} days old")
                     + "; " + packages.no_copy_hint(info, "refreshes"))
    if info["present"] and info.get("without"):
        notes.append("note: the package guard's copy of the known malicious packages has no list of "
                     f"{', '.join(info['without'])}: those downloads are not looked up in it; "
                     + packages.no_copy_hint(info, "refreshes"))
    named = sorted(where.split("/")[0] for where in package_registries_given(a))
    if named:
        notes.append(f"note: the package guard reads {', '.join(dict.fromkeys(named))} (--package-registry) by its "
                     "ecosystem's usual addresses and by the download addresses its own package lists name; a "
                     "download there it cannot attribute to a package is not judged (said once in the run's record: "
                     "sandbox-ai safeguards)")
    # (the same words `net allow --no-inspect` says during the run: RunRules.no_inspect_notes)
    unseen = RUNTIME.package_unseen_note([host for host in hosts if a.egress_all_allow or host in opened], a.no_inspect)
    if unseen:
        notes.append(f"note: {unseen}")
    return notes


_dns_lists_module = None


def load_dns_lists_module():
    """dns_lists.py (the DNS blocklists' host side), loaded once and handed this launcher's runtime."""
    global _dns_lists_module
    if _dns_lists_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_dns_lists", HERE / "dns_lists.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._modules["runtime"] = RUNTIME  # the running one: never loaded a second time
        _dns_lists_module = module
    return _dns_lists_module


def dns_lists_asker(a):
    """Who asks in this sandbox, as the records of a refused name say it: "agent", or "MCP server NAME"."""
    if getattr(a, "mcp_socket_dir", None):
        # (an instance of a start's own: fetch.1a2b3c4d - the server is fetch)
        return f"MCP server {a.mcp_socket_dir.expanduser().parent.name.partition('.')[0]}"
    return "agent"


def dns_lists_plan(a):
    """{"settings": proxy.json's and config.json's "dns_lists" (runtime.DnsBlocklists) or None, "ids", "missing",
    "unknown", "exceptions"} of this start: --dns-lists / --no-dns-lists, else your defaults' dns_lists, else the lists
    you ticked (sandbox-ai dns-lists), each of them on this machine; the names that pass anyway are yours
    (dns-lists allow, for the project) and the hosts you named exactly with --allow-host. Kept on the start."""
    done = getattr(a, "_dns_lists_plan", None)
    if done is not None:
        return done
    plan = {"settings": None, "ids": [], "missing": [], "unknown": [], "exceptions": [], "stale": [], "ticked": [],
            "empty": [], "error": None}
    try:
        lists = load_dns_lists_module()
        ids, unknown = lists.start_lists(getattr(a, "dns_lists", None), getattr(a, "no_dns_lists", False),
                                         getattr(a, "dns_lists_default", None))
        with contextlib.suppress(ValueError):  # (--no-dns-lists: your choices are not read; a damaged file said above)
            plan["ticked"] = lists.enabled_ids()
            plan["builtin"] = lists.builtin_ids()
        if ids:
            # Your choices and the lists themselves are read (and mounted) as the host's: where the agent could write
            # them (XDG_CONFIG_HOME or XDG_DATA_HOME inside a workspace) it could add its own exceptions or empty a
            # list - said, and a link planted on the way is not followed (no exceptions are read then).
            kept = []
            try:
                for path, what in ((lists.config_file(), "Your DNS blocklist choices (XDG_CONFIG_HOME)"),
                                   (lists.data_dir(), "The DNS blocklists (XDG_DATA_HOME)")):
                    inside = check_host_source(a, path, what, warn=lambda _text: None)
                    if inside:
                        warner()(f"{inside} (the agent could change what it enforces for its next start)")
                kept = lists.exceptions_for(Path(a.workspaces[0]).expanduser() if getattr(a, "workspaces", None)
                                            else None)
                # (an MCP server's sandbox: the exceptions its start handed on - the workspace here is its own)
                kept += [name for name in map(lists.clean_name, getattr(a, "dns_lists_allow", None) or []) if name]
            except ValueError as exc:
                warner()(Problem(f"{exc}; no DNS blocklist exceptions are read"))
            # --allow-host (and --allow-domain, which adds its name) lets that very name pass, not the names below
            # it: only `dns-lists allow` entries match below (review 2026-12-02 r4-4)
            named = [host.lower() for host in getattr(a, "allow_host", []) if not host.startswith("*.")]
            settings, missing = lists.proxy_settings(ids, kept, asker=dns_lists_asker(a),
                                                     muted=lists.muted_lists(), exact=named)
            state = lists.read_state()
            plan.update(ids=ids, missing=missing, exceptions=sorted(set(kept)),
                        stale=[i for i in ids if i not in missing and lists.entry_status(
                            lists.lists_by_id()[i], state.get(i), True)["stale"]])
            plan["settings"] = settings if settings["lists"] else None
            # A list file that is there but empty is dropped by the proxy and the stub without a word: said here.
            for item in settings["lists"]:
                with contextlib.suppress(OSError):
                    if lists.list_path(item["id"]).stat().st_size == 0:
                        plan["empty"].append(item["id"])
        plan["unknown"] = unknown
    except (ValueError, OSError) as exc:
        # Not "nothing ticked": the start enforces no list, said loudly here, and refused in the strict modes
        # (check_dns_lists; review 2026-12-02 r4-3).
        plan["error"] = printable(str(exc))[:600]
        warner()(Problem(f"the DNS blocklists are NOT enforced in this start (not used): {plan['error']}"))
    a._dns_lists_plan = plan
    return plan


def check_dns_lists(a):
    """The start's choice of DNS blocklists, refused where it would enforce none unnoticed (review 2026-12-02 r4-3):
    --dns-lists with --no-dns-lists (the app's Board warns of the same), --dns-lists with an id no list has (the known
    ids said), and - in the modes high and paranoid - any failure of the plan (a damaged dns-lists.json, a list the
    catalog does not know in your defaults, an unreadable folder). In the other modes the failure is said loudly and
    the run starts without lists."""
    chosen = getattr(a, "dns_lists", None)
    if chosen is not None and getattr(a, "no_dns_lists", False):
        raise ValueError("--dns-lists and --no-dns-lists together: one says which lists this run enforces, the other "
                         "that it enforces none; give one of them")
    plan = dns_lists_plan(a)
    if chosen is not None and plan["unknown"]:
        known = sorted(load_dns_lists_module().lists_by_id())
        raise ValueError(f"--dns-lists {printable(', '.join(plan['unknown']))}: no such list (the run would enforce "
                         f"none of them); the lists are: {', '.join(known)} (sandbox-ai dns-lists catalog)")
    if strict_mode(a):
        if plan["error"]:
            raise ValueError(f"the DNS blocklists cannot be set up ({plan['error']}); in the mode {a.mode} a start does "
                             "not go on without the lists it was given (--no-dns-lists to start without them)")
        if plan["unknown"]:
            raise ValueError(f"the DNS blocklists {printable(', '.join(plan['unknown']))} are not in the catalog; in the "
                             f"mode {a.mode} a start does not go on without them (sandbox-ai dns-lists catalog)")


def dns_lists_covered(a, hosts):
    """[(host, [list names])] among the allowed HOSTS (names pinned at the start) that a DNS blocklist of this start
    holds and that no exception lets pass."""
    plan = dns_lists_plan(a)
    if not plan["settings"]:
        return []
    guard = RUNTIME.DnsBlocklists(plan["settings"], load_dns_lists_module().data_dir())
    found = []
    for name in sorted(hosts):
        listed = guard.find(name)
        if listed:
            found.append((name, [listed["list_name"] or listed["list"]]))
    return found


def dns_lists_mount(a):
    """The folder with the lists, for the proxy's and the DNS stub's mount (RUNTIME.DNS_LISTS_DIR), or None."""
    plan = dns_lists_plan(a)
    return load_dns_lists_module().mount_dir() if plan["settings"] else None


def dns_lists_notes(a, covered=()):
    """What the start says about the DNS blocklists: an unknown id, a ticked list not on this machine, a stale copy,
    an allowed host a list holds (COVERED: dns_lists_covered), and (the modes high and paranoid, none ticked) the
    recommended lists."""
    plan = dns_lists_plan(a)
    mode = getattr(a, "mode", None)
    return load_dns_lists_module().start_notes(
        plan["ids"], plan["missing"], plan["unknown"], plan["stale"], covered,
        # (the built-in list is ticked by default: the recommendation is of the lists you tick yourself)
        recommend=mode in ("high", "paranoid") and not set(plan["ticked"]) - set(plan.get("builtin") or ())
        and not getattr(a, "no_dns_lists", False)
        and getattr(a, "dns_lists", None) is None, empty=plan["empty"])


def sandbox_identity(a):
    """Which sandbox this is, as its logs and questions name it: run, agent, backend, role (an agent or an
    MCP server's sandbox), and the pod, session or MCP server where there is one."""
    identity = {"run": getattr(a, "run_id", None), "agent": a.agent, "backend": a.backend,
                "role": "mcp-server" if a.mcp_socket_dir else "agent", "pod": a.pod_name, "session": a.session,
                "mcp": a.mcp_socket_dir.expanduser().parent.name if a.mcp_socket_dir else None,
                "name": getattr(a, "start_name", None)}
    return {key: value for key, value in identity.items() if value is not None}


def provider_hosts(a):
    """The agent's own provider: its model API and login hosts (--frontier adds the OpenAI and Anthropic ones,
    --llm its server), and those of the agents --with: they are providers of this run as much."""
    hosts = [host for agent in provider_agents(a) for host in PROVIDERS[agent]] + (FRONTIER if a.frontier else [])
    hosts += load_llm_module().pinned_names(a) if getattr(a, "llm", None) else []
    return list(dict.fromkeys(hosts))


def model_hosts(a):
    """The hosts of the run's model: the agent's provider (provider_hosts) and the --llm server's host, an address too -
    those whose untrusted certificate passes only where a decision names them (runtime.untrusted_named). An --llm that
    cannot be read adds nothing (the start says why elsewhere)."""
    hosts = [host for agent in provider_agents(a) for host in PROVIDERS[agent]] + (FRONTIER if a.frontier else [])
    if getattr(a, "llm", None):
        with contextlib.suppress(ValueError, KeyError, OSError, TypeError):
            hosts.append(str(load_llm_module().selection(a)[0]["parsed"]["host"]).lower())
    return list(dict.fromkeys(hosts))


def killswitch_config(a, hosts):
    """config.json's "killswitch" (runtime.cut_settings): what the supervisor needs to know of this run to cut its
    network during the run (sandbox-ai net cut). The model API as the start opened it: the addresses pinned for the
    provider's hosts (HOSTS and --llm's own pins) on 443 with their names, an --llm server by its addresses and port,
    or the host's port it listens on. An MCP server's or a probe's sandbox has no model API of its own. Behind Tor only
    the --vpn-bypass-tcp targets are the local network (everything else lies past Tor). None (said why): more host ports
    or API addresses than the kill switch tells apart (runtime.CUT_PORTS, CUT_API_LIMIT); the run starts without one."""
    pinned = {**hosts, **getattr(a, "llm_pins", {})}
    names = [] if a.mcp_socket_dir or a.probe else [name for name in provider_hosts(a) if name in pinned]
    https = sorted({str(ipaddress.ip_address(addr)) for name in names for addr in pinned[name]
                    if "/" not in str(addr)})
    tcp, loopback = [], []
    if getattr(a, "llm", None) and not (a.mcp_socket_dir or a.probe):
        parsed = load_llm_module().selection(a)[0]["parsed"]
        if parsed["loopback"]:
            loopback = [int(parsed["port"])]
        else:
            tcp = [[str(ipaddress.ip_address(addr)), int(parsed["port"])]
                   for addr in getattr(a, "llm_addresses", None) or []]
    tor = bool(getattr(a, "vpn_profile", None)) and a.vpn_profile.get("type") == "tor"
    bypass = tcp_targets(argparse.Namespace(allow_tcp=[str(v) for v in getattr(a, "vpn_bypass_tcp", None) or []])) \
        if tor else []
    # Tor's SocksPort (a profile made with --socks): the agent reaches the internet through it, past the proxy.
    socks = load_vpn_module().runtime().TOR_SOCKS_PORT if tor and (a.vpn_profile.get("tor") or {}).get("socks") \
        else None
    # Tor Browser's own SocksPort (--browser torbrowser): it reaches the internet there, past the proxy, as well.
    browser_socks = load_vpn_module().runtime().TOR_BROWSER_SOCKS_PORT \
        if tor and load_vpn_module().tor_browser_wanted(a) else None
    config = {"host_ports": host_ports(a), "api": {"https": https, "tcp": tcp, "loopback": loopback, "names": names},
              "tor": tor, "bypass": [[addr, port] for addr, port in bypass], "tor_socks": socks,
              "tor_browser_socks": browser_socks,
              "machine_host": machine_host() if on_machine(a) else (host_loopback(a) or {}).get("address"),  # (open: the host's loopback is the host part)
              "vpn_mark": getattr(a, "vpn_mark", None),
              # A start that lends its tunnel to its own MCP servers: the mark of those connections, which the cut
              # holds as the agent's own and whose TCP it ends with a reset (runtime.cut_rules).
              "lend_mark": getattr(a, "vpn_lend_mark", None)}
    try:
        RUNTIME.cut_settings(config)  # as the supervisor takes it: what it cannot tell apart, it is never handed
    except ValueError as exc:
        print(f"agent-sandbox: note: this run has no kill switch (sandbox-ai net cut): {printable(exc)}",
              file=sys.stderr)
        return None
    return config


def tool_rules_of(source):
    """SOURCE (a ruleset) has rules for the agent's own tools: a "tool" rule or default, or untrusted tool results."""
    return bool(source.get("tool") or source["defaults"].get("tool", "allow") != "allow"
                or any("agent" in entry for entry in source.get("untrusted", [])))


def hooks_active(a):
    """The agent's own tools have enforcing rules in this run (tool_rules_of a ruleset that is not an audit one):
    its hooks are installed. An audit ruleset only records: it never switches them on (nor refuses an agent without
    hooks), its tool rules are recorded when an enforcing one did (audit_tool_notes). Not in probes and MCP server
    sandboxes, where no agent runs."""
    return kits_apply(a) and any(source.get("mode") != "audit" and tool_rules_of(source)
                                 for source in load_rulesets(a))


def audit_tool_notes(a):
    """What the start says of audit rulesets whose tool rules record nothing in this run (no enforcing tool rules:
    the agent's tool hooks stay off)."""
    if not kits_apply(a) or hooks_active(a):
        return []
    return [f"note: the audit ruleset {source['name']}: its tool rules record nothing in this run - an audit ruleset "
            "never switches the agent's tool hooks on; they are on, and it is recorded, when an enforcing ruleset has "
            "tool rules (its HTTP and MCP rules are recorded as always)"
            for source in load_rulesets(a) if source.get("mode") == "audit" and tool_rules_of(source)]


def hooks_config(a):
    """config.json's "hooks" for the supervisor's answer to the hooks: the agent (its version is checked) and the
    rulesets' rules for its own tools and its tools whose results are untrusted. None without hooks."""
    if not hooks_active(a):
        return None
    return {"agent": a.agent, "rules": [
        {"name": source["name"], "version": 1, **audit_mode(source),
         "defaults": {"tool": source["defaults"]["tool"]}, "tool": source["tool"], "untrusted": [e for e in source.get("untrusted", []) if "agent" in e]}
        for source in load_rulesets(a) if tool_rules_of(source)]}


def trusted_kit_hooks(a):
    """The kits' hooks of this run that the user approved (stage_hooks in prepare_kits), in kit order."""
    return [staged for staged in getattr(a, "kit_hooks", []) if staged["trusted"] and not staged["errors"]]


def trusted_plugin_hooks(a):
    """The hooks of the run's Claude plugins that the user approved (stage_plugin_hooks in prepare_kits)."""
    return [staged for staged in getattr(a, "plugin_hooks", []) if staged["trusted"] and not staged["errors"]]


def plugin_hook_notes(a):
    """What the start says about the plugins' hooks while managed hooks are on (without them, Claude Code runs a
    plugin's hooks itself, as always): approved ones run, the others are named with the command that approves
    them."""
    if not managed_hooks(a):
        return []
    notes = []
    for item in getattr(a, "plugin_hooks", []):
        if item["errors"]:
            notes.append(f"{item['label']}: its hooks do not run: {item['errors'][0]}")
        elif not item["trusted"]:
            notes.append(f"{item['label']}: {len(item['hooks'])} hook(s) not approved: they do not run while the "
                         f"managed hooks are on; review and approve them with: sandbox-ai plugins claude trust-hooks "
                         f"{item['plugin']}")
        else:
            notes.append(f"{item['label']}: {len(item['hooks'])} approved hook(s)")
    return notes


# The agents whose hooks sandbox-ai writes into their own configuration of this start (agent_files, hermes_files):
# Qwen Code, Hermes, Pi, OpenCode 2, DSH, Letta Code, Goose. Only a start that runs the agent gets it (runs_agent).
OWN_CONFIG_HOOK_AGENTS = ("qwen", "hermes", "pi", "omp", "opencode2", "dsh", "letta", "goose")


def check_agent_hooks(a):
    """Refuse a start whose rules for the agent's own tools would not reach an agent of it: one of
    OWN_CONFIG_HOOK_AGENTS with --binary (a shell in its image gets none of its configuration, so an agent typed there
    would run without them), and an agent --with whose hooks sandbox-ai does not install (only Claude Code's,
    Codex's and OpenCode's are: companion_hook_mounts, hook_files)."""
    if not hooks_active(a):
        return
    if a.agent in OWN_CONFIG_HOOK_AGENTS and not runs_agent(a):
        raise ValueError(f"rules for the agent's own tools (a ruleset's \"tool\" rules, the mode paranoid's) hold for "
                         f"{AGENT_TITLES[a.agent]} through the configuration of a start of it, which --binary does "
                         "not get (an agent started from that program would run without them); start it without "
                         "--binary, or without such rules")
    for agent in companions(a):
        if agent in MANAGED_DIRS or agent == "opencode":
            continue  # their rule hooks beside the lead: hook_files, companion_hook_mounts
        if agent in OWN_CONFIG_HOOK_AGENTS and not runs_agent(a):
            raise ValueError(f"rules for the agent's own tools (a ruleset's \"tool\" rules, the mode paranoid's) hold "
                             f"for {AGENT_TITLES.get(agent, agent)} --with through its configuration, which a start "
                             "with --binary does not get; start without --binary, or without such rules")
        if agent not in OWN_CONFIG_HOOK_AGENTS:  # (OpenHands, nanobot: no layer a start can install hooks in)
            raise ValueError(f"rules for the agent's own tools (a ruleset's \"tool\" rules) cannot be enforced for "
                             f"{AGENT_TITLES.get(agent, agent)}, not --with {agent} either; start without such rules, "
                             f"or give it as a helper (--helper {agent}) in a start without them")


def managed_hooks(a):
    """The agent gets managed hooks this run: the rule hooks (hooks_active), approved kit hooks, or both - and Codex
    whenever a plugin of its kits brings hooks: they run only once approved (codex_plugins), so only managed hooks
    run (allow_managed_hooks_only)."""
    return hooks_active(a) or bool(trusted_kit_hooks(a)) or codex_plugin_hooks(a)


def codex_plugin_hooks(a):
    """A plugin the kits give Codex this run brings hooks (approved or not)."""
    return a.agent == "codex" and bool(getattr(a, "codex_plugins", None)) and bool(getattr(a, "plugin_hooks", None))


def hook_groups(a):
    """{EVENT: [group]} of the agent's managed hooks for Claude Code and Codex: the rule hooks first (every tool,
    before and after it runs), then each approved kit's in kit order, then the approved hooks of the run's Claude
    plugins."""
    groups = {}
    if hooks_active(a):
        groups.update(rule_groups(a.agent))
    for staged in [*trusted_kit_hooks(a), *trusted_plugin_hooks(a)]:  # the kits', then the plugins'
        for event, entries in staged["groups"].items():
            groups.setdefault(event, []).extend(
                [{**entry, "hooks": [kit_handler(a, handler) for handler in entry["hooks"]]} for entry in entries]
                if event == "PreToolUse" and hooks_active(a) else entries)
    return groups


def managed_hook_groups(a):
    """hook_groups for an agent whose hooks go into its own read-only configuration (Qwen Code's system settings,
    Hermes' managed configuration, Letta Code's start): None without managed hooks."""
    return hook_groups(a) if managed_hooks(a) else None


def module_hooks(a):
    """The run's hooks for an agent whose sandbox-ai plugin or extension loads them (Pi, OpenCode 2): {"rules": the
    rules for its own tools hold, "modules": the approved kits' modules (their paths in the sandbox, in kit order)},
    None without managed hooks."""
    if not managed_hooks(a):
        return None
    return {"rules": hooks_active(a), "modules": [f"{staged['target']}/{name}" for staged in trusted_kit_hooks(a)
                                                  for name in staged["plugins"]]}


def kit_handler(a, handler):
    """HANDLER of a kit's PreToolUse hook while rules hold, run through the wrapper (KIT_HOOK_COMMAND): a tool
    input it rewrites (updatedInput) is checked by the rules too, not only the agent's own. The wrapper keeps the
    hook's timeout; the agent waits that long plus the rules' answer."""
    timeout = handler.get("timeout", KIT_HOOK_TIMEOUT)
    return {**handler, "timeout": timeout + HOOK_AGENT_TIMEOUT,
            "command": KIT_HOOK_COMMAND.format(agent=a.agent, timeout=timeout, command=shlex.quote(handler["command"]))}


def opencode_recheck(a):
    """The rule plugin runs a second time, after the approved kits' plugins: rules hold and kit plugins run."""
    return hooks_active(a) and any(staged["plugins"] for staged in trusted_kit_hooks(a))


def rule_groups(agent):
    """{EVENT: [group]} of AGENT's rule hooks alone: every tool, before and after it runs."""
    return {event: [{"matcher": "*", "hooks": [{"type": "command", "timeout": HOOK_AGENT_TIMEOUT,
                                                "command": HOOK_COMMAND.format(agent=agent, event=event)}]}]
            for event in ("PreToolUse", "PostToolUse")}


def hook_files(a):
    """{path in the session directory: content} of the agent's hooks, as its managed configuration: Claude Code's
    managed-settings.json (allowManagedHooksOnly), Codex's requirements.toml (allow_managed_hooks_only, the hooks
    feature pinned on), both in a directory mounted read-only at MANAGED_DIRS; OpenCode's plugin, which
    OPENCODE_CONFIG_CONTENT names (with the approved kits' plugins after it). The rule hooks come first, then the
    approved kit hooks (hook_groups); nothing else runs hooks. The agents --with get the rule hooks the same way
    (the kits are the lead's)."""
    files = agent_hook_files(a, a.agent, hook_groups(a))
    if hooks_active(a):  # (the other agents --with: in their own configuration, companion_files)
        for agent in companions(a):
            if agent in MANAGED_DIRS or agent == "opencode":
                files.update(agent_hook_files(a, agent, rule_groups(agent), companion=True))
    return files


def toml_string(value):
    """VALUE as a TOML basic string. JSON's form is one, but not with ensure_ascii: it writes a character beyond
    the BMP (an emoji) as a surrogate pair, which TOML refuses, and Codex would then ignore its managed hooks."""
    text = str(value)
    if any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise ValueError(f"a hook holds an unpaired surrogate: {printable(text)[:80]}")
    return json.dumps(text, ensure_ascii=False)


def agent_hook_files(a, agent, groups, companion=False):
    """hook_files for one AGENT of the run with the hook GROUPS (Claude Code, Codex) it gets."""
    if agent == "claude":
        settings = {"allowManagedHooksOnly": True, "hooks": groups}
        return {"claude-code/managed-settings.json": json.dumps(settings, indent=2) + "\n"}
    if agent == "codex":
        lines = ["# sandbox-ai: the agent's hooks (docs/guide/approvals.md, Rulesets: \"The agent's own tools\"; Kits: hooks)"]
        if companion or groups or managed_hooks(a):  # not for a run that has only the kits' plugins' requirements
            lines += ["allow_managed_hooks_only = true", "", "[features]", "hooks = true"]
        for event, entries in groups.items():
            for entry in entries:
                lines += ["", f"[[hooks.{event}]]", f"matcher = {toml_string(entry.get('matcher', '*'))}"]
                for handler in entry["hooks"]:
                    lines += ["", f"[[hooks.{event}.hooks]]", 'type = "command"',
                              f"command = {toml_string(handler['command'])}"]
                    lines += [f"timeout = {handler['timeout']}"] if "timeout" in handler else []
        if not companion:
            lines += codex_plugin_requirements(a)
        return {"codex/requirements.toml": "\n".join(lines) + "\n"}
    if agent != "opencode":  # the newer agents' hooks are part of their own configuration (agent_files)
        return {}
    files = {PurePosixPath(OPENCODE_HOOK_PLUGIN).name: OPENCODE_HOOKS_JS} if hooks_active(a) else {}
    if opencode_recheck(a) and not companion:
        files[PurePosixPath(OPENCODE_HOOK_RECHECK).name] = OPENCODE_HOOKS_JS.replace(
            "const RECHECK = false;", "const RECHECK = true;", 1)
    return files


def codex_plugin_requirements(a):
    """Lines of Codex's requirements.toml for the kits' plugins of this run (a.codex_plugins): marketplace sources
    restricted to the empty folders its configuration names for them - so Codex fetches no other marketplace, not
    even OpenAI's curated one (codex-rs/core-plugins manager.rs: maybe_start_curated_repo_sync_for_config), and loads
    no plugin of another - and no MCP server of any plugin (an empty list of allowed ones for each: they would run
    beside sandbox-ai's MCP gateway)."""
    given = getattr(a, "codex_plugins", None) or []
    if not given:
        return []
    lines = ["", "# sandbox-ai: the kits' plugins (docs/guide/workspace.md, Kits: plugins for Codex)", "[marketplaces]",
             "restrict_to_allowed_sources = true"]
    for name in dict.fromkeys(item["marketplace"] for item in given):
        lines += ["", f"[marketplaces.allowed_sources.{toml_string(name)}]", 'source = "local"',
                  f"path = {toml_string(codex_plugin_marketplace(name))}"]
    for item in given:
        lines += ["", f"[plugins.{toml_string(item['id'])}.mcp_servers]"]
    return lines


def codex_plugin_config(a):
    """{table: [(key, TOML)]} for Codex's managed_config.toml (the layer above -c and every config.toml): the kits'
    plugins on, each marketplace configured as an empty local folder (codex_plugin_marketplace), no plugins of the
    ChatGPT account (features.remote_plugin: they would be downloaded at run time, unpinned)."""
    given = (getattr(a, "codex_plugins", None) or []) if a.agent == "codex" else []
    if not given:
        return {}
    tables = {"features": [("remote_plugin", "false")]}
    for name in dict.fromkeys(item["marketplace"] for item in given):
        tables[f"marketplaces.{toml_string(name)}"] = [("source_type", '"local"'),
                                                       ("source", toml_string(codex_plugin_marketplace(name)))]
    for item in given:
        tables[f"plugins.{toml_string(item['id'])}"] = [("enabled", "true")]
    return tables


def hook_mount(a, session):
    """(directory in SESSION, target) of the agent's managed configuration with its hooks (Claude Code's: or the
    network note), mounted read-only; None without hooks, and for OpenCode (its plugin lies in the session directory,
    mounted anyway)."""
    if hermes_managed(a):  # Hermes' managed configuration, with or without hooks (hermes.py)
        hermes = load_hermes_module()
        return Path(session) / hermes.SESSION_DIR, hermes.MANAGED_DIR
    if agent_managed(a):  # DSH's patch, Qwen Code's system settings, Goose's, OpenHands', nanobot's, Letta Code's start, Pi's extension
        module = agent_module(a.agent)
        return Path(session) / module.SESSION_DIR, module.MANAGED_DIR
    # Claude Code's: its hooks, and the network note as its managed CLAUDE.md (note_files).
    if a.agent not in MANAGED_DIRS or not (managed_hooks(a) or a.agent == "claude" and start_note(a)
                                           or a.agent == "codex" and getattr(a, "codex_plugins", None)):
        return None
    return Path(session) / PurePosixPath(MANAGED_DIRS[a.agent]).name, MANAGED_DIRS[a.agent]


def companion_hook_mounts(a, session):
    """[(directory in SESSION, target)]: the managed configuration of each agent --with (Claude Code, Codex), with
    its rule hooks, mounted read-only like the lead's (hook_mount)."""
    if not hooks_active(a):
        return []
    return [(Path(session) / PurePosixPath(MANAGED_DIRS[agent]).name, MANAGED_DIRS[agent])
            for agent in companions(a) if agent in MANAGED_DIRS]


HELPER_TAINT_RULE = {"id": "helper-task-of-a-tainted-run", "tool": "ask", "when": {"tainted": True},
                     "decision": "ask", "reason": "a task for the helper from a run that untrusted content tainted: "
                                                  "the helper's own run is not tainted by it"}


MCP_CALL_LEAD = 5  # seconds the run's relay ends an unanswered tool call before its agent stops waiting


def mcp_call_timeout(a, name):
    """Seconds the run's relay gives one tool call of MCP server NAME (McpConnection.overdue): MCP_CALL_LEAD fewer than
    its agent waits (mcp_tool_timeouts: the server's tool_timeout, `mcp set --tool-timeout`), at least 10 - the agent
    hears why, the server is told to stop. Claude Code waits as long as the longest of the run's servers for each."""
    seconds = mcp_tool_timeouts(a).get(name) or mcp_tool_timeouts_of(a, [name])[name]
    return max(10, seconds - MCP_CALL_LEAD)


def mcp_relay_config(a, name):
    """What the supervisor's relay of MCP server NAME checks for this run: the rules that hold only in tainted
    runs and the tools whose results are untrusted (the server's own gateway has the rest)."""
    sources = []
    for source in load_rulesets(a):
        rules = [rule for rule in source["mcp"] if rule.get("when") and ("*" in rule["server"] or name in rule["server"])]
        untrusted = [entry for entry in source.get("untrusted", []) if "server" in entry
                     and ("*" in entry["server"] or name in entry["server"])]
        if rules or untrusted:
            sources.append({"name": source["name"], "version": 1, **audit_mode(source), "mcp": rules, "untrusted": untrusted})
    if "helper" in ((getattr(a, "helper_definitions", None) or {}).get(name) or {}):
        # A helper's run has a taint of its own (its sandbox's supervisor): a lead that untrusted content tainted
        # would hand it, unasked, what the rules for tainted runs hold for the lead itself. Its task is asked then.
        sources.append({"name": "helper", "version": 1, "mcp": [HELPER_TAINT_RULE], "untrusted": []})
    # What the server asks of the agent's side is judged here, in the run's relay, and only here (the server's own
    # gateway passes it on): the rules that name such methods (a "/" in their tool pattern) and the MCP default of
    # each ruleset, and what the project allowed always (approved.json "mcp_requests": "Allow always" of a question).
    requests = []
    for source in load_rulesets(a):
        rules = [rule for rule in source["mcp"] if not rule.get("when") and any("/" in p for p in rule["tool"])
                 and ("*" in rule["server"] or name in rule["server"])]
        if rules or source["defaults"]["mcp"] == "deny":
            requests.append({"name": source["name"], "version": 1, **audit_mode(source),
                             "defaults": {"mcp": source["defaults"]["mcp"]}, "mcp": rules})
    remembered = []
    if a.workspaces:
        with contextlib.suppress(OSError, ValueError):
            remembered = load_approvals_module().requests_for(Path(a.workspaces[0]).expanduser(), name)
    held = (getattr(a, "helper_definitions", None) or {}).get(name)
    ssh = {"ssh": {"key": held["ssh_key"].get("name")}} if isinstance(held, dict) and isinstance(held.get("ssh_key"), dict) \
        else {}  # (an SSH key's server: this run's relay counts what was refused - and tells the human - for this run)
    # roots/list (the agent's folder names, for a server in a sandbox of its own) passes without a question where no
    # rule names it - asked in the strict modes, as before (review D 2026-12-20, D8), and for a server outside a sandbox
    # of its own (review round 2, R2 #7: one reached at its endpoint, on this host or your network)
    quiet = {} if strict_mode(a) or not mcp_sandboxed(a, name) else {"quiet_requests": ["roots/list"]}
    return {"server": name, "rules": sources, "server_requests": "ask", "request_rules": requests,
            "redact_activity": redact_activity(a), **quiet, "call_timeout": mcp_call_timeout(a, name),
            "remembered_requests": remembered, **ssh, **({"network": True} if mcp_reaches_on_its_own(a, name) else {}),
            **({"tools_pin": mcp_tools_pin(a, name)} if kits_apply(a) and a.workspaces else {})}


def mcp_tools_pin(a, name):
    """The tool definitions of MCP server NAME pinned for this run's project (mcp_pins.py: {"pins": {tool: digest}
    or None, "definitions", "lint": the hidden-text checker's patterns, lint.pattern_data}): the run's relay asks
    about a change. An unreadable store: none (asked as a first list), never a failed start."""
    lint = load_lint_module().pattern_data()
    try:
        return load_mcp_pins_module().relay_pin(Path(a.workspaces[0]).expanduser().resolve(), name, lint)
    except (OSError, ValueError) as exc:
        LOG.info("mcp", f"the pinned tool definitions of {printable(name)} could not be read: {printable(exc)}")
        return {"pins": None, "definitions": {}, "lint": lint}


_mcp_pins_module = None


def load_mcp_pins_module():
    """mcp_pins.py: the MCP tool definitions pinned per project."""
    global _mcp_pins_module
    if _mcp_pins_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_mcp_pins", HERE / "mcp_pins.py")
        with LOADING:
            if _mcp_pins_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _mcp_pins_module = loaded
    return _mcp_pins_module


_mcp_budget_module = None


def load_mcp_budget_module():
    """mcp_budget.py: the MCP tools a start's model would see, against the budget of its class."""
    global _mcp_budget_module
    if _mcp_budget_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_mcp_budget", HERE / "mcp_budget.py")
        with LOADING:
            if _mcp_budget_module is None:
                loaded = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(loaded)
                _mcp_budget_module = loaded
    return _mcp_budget_module


def mcp_tool_budget(a):
    """The MCP tools the model of an --llm start would see, against the budget of the model's class
    (mcp_budget.start_report: the count from each server's pin for the project, else its catalog's list; the
    budget; the servers to leave out), with "endpoint" (--llm's server); None without --llm, for a model of no class
    with nothing to count, or when the endpoint, the profiles or the definitions cannot be read - a warning at most,
    never a failed start."""
    if not getattr(a, "llm", None) or getattr(a, "mcp_socket_dir", None) or getattr(a, "probe", False):
        return None
    try:
        llm = load_llm_module()
        found, model = llm.selection(a)
        servers = {**load_mcp_module().definitions(getattr(a, "project_document", None)),
                   **(getattr(a, "helper_definitions", None) or {})} if a.mcp else {}
        project = a.workspaces[0] if getattr(a, "workspaces", None) else None
        report = load_mcp_budget_module().start_report(model, list(dict.fromkeys(a.mcp or [])), project, servers,
                                                       llm.profile_table())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        LOG.info("mcp", f"the MCP tools of this start are not counted: {printable(exc)}")
        return None
    return {**report, "endpoint": found["name"]} if report is not None else None


def pin_mcp_tools_after_run(a, say=None):
    """After the run: the first tool lists its relay saw of servers without a pin, pinned for the project
    (mcp_pins.pin_after_run); each said. Never fails the end of the run."""
    say = say or (lambda line: print(f"agent-sandbox: {line}", file=sys.stderr))
    control = getattr(a, "control_dir", None)
    if not control or not a.workspaces or not kits_apply(a):
        return []
    try:
        notes = load_mcp_pins_module().pin_after_run(Path(a.workspaces[0]).expanduser().resolve(), control)
    except Exception as exc:  # noqa: BLE001 - the run's end goes on; the next run asks as for a first list
        say(f"the MCP tool definitions this run saw were not pinned: {printable(str(exc))[:300]}")
        return []
    notes = [*(getattr(a, "live_pin_notes", None) or []), *notes]  # (pinned meanwhile: mcp_pins.watch; said now)
    for note in notes:
        say(printable(note))
    return notes


def relay_definitions(a):
    """{name: definition} of the MCP servers this start's relays may serve (the project's and yours, its helpers' and
    SSH keys'), read once per start (a.relay_definitions); None where they cannot be read."""
    servers = getattr(a, "relay_definitions", None)
    if servers is None:
        try:
            servers = {**load_mcp_module().definitions(getattr(a, "project_document", None)),
                       **(getattr(a, "helper_definitions", None) or {})}
        except (OSError, ValueError):
            return None
        a.relay_definitions = servers
    return servers


def mcp_sandboxed(a, name):
    """Whether MCP server NAME runs in a sandbox of its own that sandbox-ai made: an image's or a root file system's
    container, a command's sandbox, a helper's or an SSH key's run - not one reached at its endpoint (mcp.is_endpoint:
    a server of yours on this host or your network, Burp's, x64dbg's). Unknown or unreadable: not."""
    definition = (relay_definitions(a) or {}).get(name)
    return isinstance(definition, dict) and "endpoint" not in definition and any(
        key in definition for key in ("image", "rootfs", "command", "helper"))


def mcp_reaches_on_its_own(a, name):
    """MCP server NAME reaches the network from a container of its own that its bridge starts on the host (an image
    server with network, behind a VPN or not): no sandbox and supervisor of its own that the run's kill switch (net
    cut) reaches, so the run's relay holds the cut for it (runtime.McpGateway.cut_refusal). A command server or a
    helper has its own (net.related_runs cuts it). A definition that cannot be read counts as one."""
    servers = relay_definitions(a)  # read once per start (the relays of all its servers)
    if servers is None:
        return True
    definition = servers.get(name)
    if not isinstance(definition, dict) or not ("image" in definition or "rootfs" in definition):
        return False
    return definition.get("network", "none") != "none"


def proxy_rules(a, hosts):
    """proxy.json's "rules" (the rulesets with HTTP rules, --allow-http aside: it comes as http_rules) and
    "pinned" (the run's host addresses, so that a host's rules hold for its bare address too)."""
    rules = [{"name": source["name"], "version": 1, **audit_mode(source),
              "defaults": {"http": source["defaults"]["http"]}, "http": source["http"], "untrusted": [entry for entry in source.get("untrusted", []) if "host" in entry]}
             for source in load_rulesets(a)
             if source["name"] != "--allow-http" and (source["http"] or source["defaults"]["http"] != "allow"
                                                       or any("host" in entry for entry in source.get("untrusted", [])))]
    # The addresses always, also without rules now: rules reloaded during the run hold for bare addresses too.
    return {"rules": rules, "pinned": {name: list(values) for name, values in hosts.items()}}


def write_proxy_files(a, directory, hosts, log_name):
    """The proxy's private directory (mounted at PROXY_DIR, hidden from the agent): proxy.json, and for the
    push check push.json (the full rules, your own included) and privacy.py."""
    config = proxy_config(a, hosts, log_name)
    files = {"proxy.json": json.dumps(config)}
    if config["push_check"]:
        privacy = load_privacy_module()
        context = privacy_context(a)
        derived = privacy.derived_rules(context)
        workspaces = []
        try:
            for src, dest in workspace_targets(a):
                # Each workspace with its own project's rules (read-only ones too: their commits can be pushed).
                project = Path(src).expanduser().resolve().name
                rules = privacy.builtin_rules().add(derived).add(privacy.user_rules(privacy_rules_dir(a), project))
                workspaces.append({"path": dest, "rules": privacy.rules_document(rules)})
        except privacy.RulesUnavailable as exc:
            raise ValueError(f"--privacy-rules: {exc}") from None
        # `sandbox-ai workspace add` writes push-added.json beside it: these rules plus the new project's own.
        a.push_check_dir = directory
        canaries = getattr(a, "canary_plan", None)
        try:  # a text published while no workspace is checked: the built-in, derived and your global rules
            publish_rules = privacy.rules_document(privacy.builtin_rules().add(derived).add(
                privacy.user_rules(privacy_rules_dir(a), None)))
        except privacy.RulesUnavailable as exc:
            raise ValueError(f"--privacy-rules: {exc}") from None
        files["push.json"] = json.dumps({"mode": a.privacy_check, "own_hosts": privacy.private_hosts(context),
                                         "workspaces": workspaces, "publish_rules": publish_rules,
                                         "derived": privacy.rules_document(privacy.Rules().add(derived)),
                                         **({"canaries": canaries.push_entry(),
                                             "canary_block": canaries.decisions["on_send"] != "report"}
                                            if canaries else {})})
        files["privacy.py"] = (HERE / "privacy.py").read_text()
    for name, content in files.items():
        (directory / name).write_text(content)
        (directory / name).chmod(0o600)
    return config


def check_traffic_limit(value, origin):
    """VALUE (MiB of one record of the LLM traffic log) as an int in LLM_TRAFFIC_LIMIT_MIB, else ValueError."""
    low, high = LLM_TRAFFIC_LIMIT_MIB
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise ValueError(f"{origin}: a number of MiB from {low} to {high}")
    return value


def budget_usd(value, origin="--budget"):
    """--budget USD (also "budget" in the defaults and the project file): a number of USD from 0 to 1000000."""
    if isinstance(value, bool):
        raise argparse.ArgumentTypeError(f"{origin}: a number of USD")
    try:
        number = float(str(value).strip().removeprefix("$"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{origin}: {value!r} is no number of USD") from None
    if not 0 <= number <= 1_000_000:
        raise argparse.ArgumentTypeError(f"{origin}: from 0 to 1000000 USD")
    return round(number, 6)


def check_budget(a):
    """--budget (also the project file's "budget") needs the connection proxy: it prices each model request and
    refuses the one past the budget - with --no-proxy nothing would hold it. (--offline: nothing is spent.)"""
    if getattr(a, "budget", None) is not None and a.no_proxy and not a.offline:
        raise proxy_ways(a, "--budget needs the connection proxy (it prices every model request and refuses the one "
                            "past the budget); drop " + given_from(a, "--no-proxy"), "--budget")


def run_budget(a):
    """(USD or None, where it came from) of this run's --budget: the option (or the project file's "budget"), else your
    defaults' "budget"."""
    if getattr(a, "budget", None) is not None:
        return a.budget, "--budget"
    if getattr(a, "budget_default", None) is not None:
        return a.budget_default, str(defaults_file())
    return None, None


_spend_module = None


_session_login_module = None


_claude_token_module = None


def load_claude_token_module():
    """claude_token.py (Claude Code's setup token: kept, given to a start through the proxy), loaded once and given
    this launcher."""
    global _claude_token_module
    if _claude_token_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_ai_claude_token", HERE / "claude_token.py")
        with LOADING:
            if _claude_token_module is None:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module._launcher = RunningLauncher()
                _claude_token_module = module
    return _claude_token_module


def load_session_login_module():
    """session_login.py (a session's login: listed, imported, copied into a start, written back), loaded once and
    given this launcher."""
    global _session_login_module
    if _session_login_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_session_login", HERE / "session_login.py")
        with LOADING:
            if _session_login_module is None:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                module._modules["launcher"] = RunningLauncher()
                _session_login_module = module
    return _session_login_module


def load_spend_module():
    """spend.py (prices, budgets, the spend logs), loaded once."""
    global _spend_module
    if _spend_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_spend", HERE / "spend.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._modules["runtime"] = RUNTIME
        if run_net_module() is not None:  # (the run's net.py, not one of its own: 0.75 MiB)
            module._modules.setdefault("net", run_net_module())
        _spend_module = module
    return _spend_module


_limits_module = None


def load_limits_module():
    """limits.py (the limits an account or key has left: the store, the warnings, the active polls), loaded once."""
    global _limits_module
    if _limits_module is None:
        spec = importlib.util.spec_from_file_location("sandbox_limits", HERE / "limits.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module._modules["runtime"] = RUNTIME
        _limits_module = module
    return _limits_module


def usage_limits_settings(a):
    """Your default usage_limits (limits.settings: passive, warn, interval, poll, subscription, admin) over the built-in
    values - after the defaults were read (a.usage_limits_default)."""
    return load_limits_module().settings(getattr(a, "usage_limits_default", None))


def spend_config(a):
    """proxy.json's "spend": the prices and the budgets of this run (spend.proxy_config); your damaged spend.json
    stops the start (its limits could not hold)."""
    spend = load_spend_module()
    workspaces = getattr(a, "workspaces", None) or [os.getcwd()]
    workspace = Path(getattr(a, "workspace", None) or workspaces[0])
    try:
        config = spend.proxy_config(getattr(a, "run_id", None), default_log_dir(workspace).name, str(workspace),
                                    a.agent, load_activity_module().session_name(a), getattr(a, "start_name", None),
                                    run_budget(a)[0])
    except ValueError as exc:
        raise ValueError(f"{exc} (sandbox-ai spend: fix or remove it - its limits must hold for this start)") from None
    a.spend_budgets = config["budgets"]  # (start_spend_watch)
    config["limits"] = usage_limits_settings(a)["passive"]  # (the proxy reads the limits of the answers' headers)
    return config


def spend_plan(a):
    """The dry run's "spend": the run's budget, where it came from, your limits."""
    budget, origin = run_budget(a)
    try:
        limits = [load_spend_module().limit_label(entry) for entry in load_spend_module().limits()]
    except ValueError as exc:
        limits = [f"unreadable: {exc}"]
    return {"budget": budget, "origin": origin, "limits": limits, "counted": proxy_enabled(a),
            "file": "spend-TIME-RUN.jsonl" if proxy_enabled(a) else None}


def start_spend_watch(a):
    """The budget warnings of this run's proxy to you (desktop, phone: notify's "budget") and, for a day's or month's
    limit, what other runs spend of it to the proxy; None without a spend log or a budget."""
    name = getattr(a, "spend_log_name", None)
    budgets = getattr(a, "spend_budgets", None)
    if not name or not budgets or not a.log_dir:
        return None
    spend = load_spend_module()
    run = getattr(a, "start_name", None) or getattr(a, "run_id", None)

    def notify(title, text, record):
        approvals = load_approvals_module()
        if hasattr(approvals, "phone"):
            approvals.phone("budget", text, run=run)
        approvals.desktop_notification(title, text)

    def tell(others):
        if getattr(a, "control_dir", None):
            load_starts_module().module("net").ask(a.control_dir, {"op": "spend", "others": others})
    return spend.SpendWatch(Path(a.log_dir).expanduser() / name, getattr(a, "run_id", None), budgets, notify,
                            tell).start()
