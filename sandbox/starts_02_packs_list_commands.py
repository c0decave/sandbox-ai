# Part 2 of 2 of sandbox/starts.py: not a module. starts.py runs it in its own namespace (run_part), after the part before
# it and before the part after it, so that the names are the ones of starts.py.
def pack_candidates(found, days=None, names=()):
    """The stopped kept starts of FOUND whose HOME gc --pack would pack: not packed yet, unused for more than DAYS
    days (all without DAYS), of NAMES (all without)."""
    sessions = module("sessions")
    cutoff = time.time() - days * 86400 if days is not None else None
    chosen = []
    for entry in chosen_homes(found, names):
        if not stopped_kept(entry):
            if names:
                raise ValueError(f"{launcher_printable(entry['name'])} is {entry.get('state')}"
                                 + ("" if entry.get("keep") else " and keeps no HOME") + ": only the HOME of a "
                                 "stopped kept start is packed")
            continue
        directory = sessions.session_dir(entry["id"])
        if sessions.homepack().packed(directory) or not (directory / "home").is_dir():
            continue
        used = seconds(entry.get("last_used"))
        if cutoff is not None and (used is None or used > cutoff):
            continue
        chosen.append(entry)
    return chosen


def pack_homes(found, out=print):
    """Pack the HOMEs of FOUND (pack_candidates), each under its start's lock and only while it is stopped and Podman
    says it does not run (homepack.pack: written, read back and compared, then the HOME removed). {"packed": [{"name",
    "id", "bytes", "archive_bytes", "archive"}], "skipped": [{"name", "reason"}]}."""
    statedirs, sessions = module("statedirs"), module("sessions")
    packs = sessions.homepack()
    result = {"packed": [], "skipped": []}
    # (the download caches are left out of the archive: the tools fetch them again; prune_caches false packs them)
    skip = statedirs.classes().skip_in_pack() if prune_caches_on() else None
    for entry in found:
        shown = launcher_printable(entry["name"])
        try:
            with sessions.session_lock(entry["id"]):
                data = sessions.load(entry["id"])
                if sessions.status(entry["id"], data) != "stopped" or not sessions.keeps_home(data):
                    raise ValueError("it is not stopped any more")
                if sessions.lost(entry["id"], data) is None:
                    raise ValueError("Podman does not answer whether it still runs in its pod")
                if sessions.transfer_running(entry["id"]):
                    raise ValueError("a copy or move of it reads its HOME now")
                directory = sessions.session_dir(entry["id"])
                size = statedirs.Scan().size(directory / "home")
                out(f"packing the HOME of {shown} ({statedirs.human(size)}) ...")
                record = packs.pack(directory, size=size, skip=skip)
        except (OSError, ValueError, packs.PackError) as exc:
            result["skipped"].append({"name": entry["name"], "reason": str(exc)})
            continue
        LOG.info("starts", f"gc --pack: the HOME of {entry['name']} packed: {statedirs.human(size)} into "
                           f"{statedirs.human(record['archive_bytes'])} ({record['archive']})")
        result["packed"].append({"name": entry["name"], "id": entry["id"], "bytes": size,
                                 "archive_bytes": record["archive_bytes"], "archive": record["archive"],
                                 "left_out": record.get("left_out") or []})
    return result


# -- transcripts compacted, the storage check and its rules (storage.py) --------------------------------------------

def with_storage(found):
    """FOUND (entries()) with each start's size at the last storage check and its growth since the check before
    ("storage": {"bytes", "growth", "measured", "since"}; none before a check) - one small file read."""
    try:
        sizes = module("storage").last_sizes()
    except (OSError, ValueError):
        sizes = {}
    return [{**entry, "storage": sizes[entry["id"]]} if isinstance(entry.get("id"), str) and entry["id"] in sizes
            else entry for entry in found]


def with_load(found):
    """FOUND with "load" on each start that runs: what it keeps working at the limit of - memory, swap, CPU at 80 % or
    more for most of the last 10 minutes ({"resource", "level": warning or critical (95 %), "percent", "limit",
    "since", "argv": the limits command that raises it, "text", "advice"}; load_watch.py through the system monitor's
    live record), [] for none. One small file read per running start, nothing measured here."""
    if not any(entry.get("state") in ("running", "paused") and isinstance(entry.get("run"), str) for entry in found):
        return found
    try:
        monitor = module("monitor")
    except Exception:  # noqa: BLE001 - a listing never fails for its marks
        return found
    for entry in found:
        if entry.get("state") in ("running", "paused") and isinstance(entry.get("run"), str):
            try:
                entry["load"] = monitor.load_of(entry["run"])
            except Exception:  # noqa: BLE001 - a run without its monitor's record lists without warnings
                entry["load"] = []
    return found


def with_marks(found):
    """FOUND with the storage sizes (with_storage), the load (with_load) and "older_image": True on each start that
    runs on an older image than its name has now (image_refresh.marked: a restart takes the newer one; Podman asked
    only when one runs)."""
    found = with_load(with_storage(found))
    try:
        return module("image_refresh").marked(found)
    except Exception:  # noqa: BLE001 - a listing never fails for its marks
        return found


def compact_transcripts(found, days, dry_run=False, skipped=None, deadline=None):
    """The transcripts older than DAYS days of the kept HOMEs of FOUND compacted in place (storage.compact_home) -
    also of a start that runs, is paused or orphaned: its agent only appends to the newest file of a conversation,
    which is never taken, and a file written meanwhile is left as it was. Each under its start's lock (one a command
    starts or stops meanwhile is left alone, into SKIPPED), never a packed HOME. [{"name", "id", "state", "files",
    "bytes", "saved", "items", "errors"}] of the starts with something compacted (DRY_RUN: that would be)."""
    storage, sessions = module("storage"), module("sessions")
    done = []
    for entry in found:
        if entry.get("kind") == "mcp" or not entry.get("keep") or entry.get("state") in ("damaged", None):
            continue
        try:
            with sessions.session_lock(entry["id"]):
                directory = sessions.session_dir(entry["id"])
                if sessions.homepack().packed(directory) or sessions.transfer_running(entry["id"]):
                    continue
                home = directory / "home"
                if home.is_symlink() or not home.is_dir():
                    continue
                result = storage.compact_home(home, days, dry_run, deadline=deadline)
        except (OSError, ValueError) as exc:  # busy (another command holds it), or gone meanwhile
            if skipped is not None:
                skipped.append({"name": entry["name"], "reason": str(exc)})
            continue
        if result["files"] or result["errors"]:
            done.append({"name": entry["name"], "id": entry["id"], "state": entry.get("state"), **result})
        if not dry_run and result["files"]:
            LOG.info("starts", f"gc: compacted {result['files']} transcript(s) of {entry['name']} "
                               f"({statedirs_human(result['bytes'])}, {statedirs_human(result['saved'])} freed)")
    return done


def statedirs_human(size):
    return module("statedirs").human(size)


def project_logs(entry, days, dry_run=False):
    """The log files of the project folder of the start ENTRY (its main workspace's logs/PROJECT-HASH) not written
    for more than DAYS days (statedirs.old_logs: never the log a running run writes), removed unless DRY_RUN.
    {"folder", "files", "bytes", "removed", "errors"}."""
    statedirs = module("statedirs")
    result = {"folder": None, "files": 0, "bytes": 0, "removed": [], "errors": []}
    workspace = entry.get("workspace")
    if not isinstance(workspace, str) or not workspace.startswith("/"):
        return result
    folder = module("activity").default_log_dir(Path(workspace))
    result["folder"] = str(folder)
    runs = registered_runs()
    busy = [record["log_dir"] for record in runs.values() if isinstance(record.get("log_dir"), str)]
    found = [item for item in statedirs.old_logs(None, days, set(runs), busy)
             if os.path.dirname(item["path"]) == str(folder)]
    result.update(files=len(found), bytes=sum(item["bytes"] for item in found))
    if not dry_run and found:
        gone = statedirs.remove_old_logs(found, days)
        result.update(removed=gone["removed"], bytes=gone["bytes"], errors=gone["errors"])
        LOG.info("starts", f"gc: removed {len(gone['removed'])} log file(s) of {entry['name']}'s project older than "
                           f"{days} days ({statedirs.human(gone['bytes'])})")
    return result


def apply_rules(found=None, dry_run=False, settings=None):
    """The automatic storage rules of your defaults (storage.RULES, each off unless set): the stopped kept starts
    unused for storage_caches_days have their download caches emptied, the transcripts older than
    storage_compact_days compacted (also of a running start: compact_transcripts), the stopped kept starts unused for
    storage_pack_days packed (pack_homes), the log folders not written for storage_logs_days removed. Each action
    logged and kept to be said in the next check's notice (DRY_RUN: only listed). {"settings", "actions": [{"rule",
    "name", "bytes", "files"}], "skipped"}."""
    storage = module("storage")
    settings = storage.settings() if settings is None else settings
    found = entries(True, prune=False) if found is None else found
    result = {"settings": {key: settings.get(key) for key in storage.RULES}, "actions": [], "skipped": [],
              "dry_run": dry_run}
    now = time.time()

    def unused(entry, days):
        when = seconds(entry.get("last_used"))
        return stopped_kept(entry) and when is not None and when <= now - days * 86400
    days = settings.get("storage_caches_days")
    if days:
        sizes = {}
        for item in clear_caches([entry for entry in found if unused(entry, days)], dry_run):
            sizes[item["name"]] = sizes.get(item["name"], 0) + item["bytes"]
        result["actions"] += [{"rule": "caches", "name": name, "bytes": size} for name, size in sizes.items()]
    days = settings.get("storage_compact_days")
    if days:
        result["actions"] += [{"rule": "compact", "name": item["name"], "bytes": item["saved"], "files": item["files"]}
                              for item in compact_transcripts(found, days, dry_run, result["skipped"])
                              if item["files"]]
    days = settings.get("storage_pack_days")
    if days:
        chosen = pack_candidates(found, days)
        if dry_run:
            result["actions"] += [{"rule": "pack", "name": entry["name"], "bytes": 0} for entry in chosen]
        elif chosen:
            packed = pack_homes(chosen, out=lambda line: None)
            result["skipped"] += packed["skipped"]
            result["actions"] += [{"rule": "pack", "name": item["name"],
                                   "bytes": max(0, item["bytes"] - item["archive_bytes"])} for item in packed["packed"]]
    days = settings.get("storage_logs_days")
    if days:
        result["actions"] += [{"rule": "logs", "name": item["name"], "bytes": item["bytes"]}
                              for item in remove_old_log_folders(days, dry_run, result["skipped"])]
    if not dry_run and result["actions"]:
        for action in result["actions"]:
            LOG.info("starts", f"storage rule: {storage.action_text(action)}")
        storage.note_actions([{**action, "time": iso(now)} for action in result["actions"]])
    return result


def plan_item(kind, what, size, argv, start=None, safe=False, estimate=False, checked=False):
    """One recommendation of the storage check: what, how much it frees, the exact command, whether it is safe while
    starts run (else: only for a start that is stopped - gc leaves one that was started meanwhile alone)."""
    return {"key": f"{kind}:{start['id'] if start else '-'}", "kind": kind, "start": start["name"] if start else None,
            "id": start["id"] if start else None, "state": start.get("state") if start else None, "what": what,
            "bytes": int(size), "estimate": estimate, "argv": argv, "command": "sandbox-ai " + shlex.join(argv),
            "safe_running": safe, "checked": checked}


def start_plan(item, full=False):
    """The storage check's recommendations for one start (ITEM: a start of usage(), or of usage_detail() with FULL:
    the Storage view of that start - every action, also those not recommended)."""
    storage, statedirs = module("storage"), module("statedirs")
    sessions = module("sessions")
    name, state, plan = item["name"], item.get("state"), []
    home_info = item.get("home") if isinstance(item.get("home"), dict) else item
    directory = sessions.session_dir(item["id"])
    packed = sessions.homepack().packed(directory)
    if not item.get("keep") or item.get("kind") == "mcp":
        return plan
    stopped = state == "stopped"
    kinds = [entry for entry in home_info.get("items") or [] if isinstance(entry, dict)]
    if stopped and not packed:
        caches = sum((home_info.get("caches") or {}).values())
        if caches or full:
            plan.append(plan_item("caches", "empty its download caches (pip, uv, npm, Cargo, Go, Playwright's "
                                  "browsers ...; filled again when needed)", caches,
                                  ["gc", "--only", "--caches", "--home", name, "--yes"], item, checked=True))
        models = sum((home_info.get("models") or {}).values())
        if models or full:
            plan.append(plan_item("models", "empty its downloaded models (Hugging Face ...) and caches; fetched "
                                  "again by their tools, which can be slow", models,
                                  ["gc", "--only", "--caches", "--models", "--home", name, "--yes"], item))
        build = sum(entry["bytes"] for entry in kinds if entry.get("kind") == "build")
        if build or full:
            plan.append(plan_item("build", "remove its build output and temp folders (node_modules, target/, "
                                  "virtualenvs ...; made again by a build)", build,
                                  ["gc", "--only", "--build-output", "--home", name, "--yes"], item))
        tools = sum(entry["bytes"] for entry in kinds if entry.get("kind") == "toolchains"
                    and entry.get("path") in statedirs.REMOVABLE_TOOLCHAINS)
        if tools or full:
            plan.append(plan_item("toolchains", "remove its toolchains (rustup, nvm, SDKMAN, pyenv ...; their tools "
                                  "install them again)", tools, ["gc", "--only", "--toolchains", "--home", name,
                                                                 "--yes"], item))
        if full:
            old = statedirs.home_removable(statedirs.Scan(), directory / "home", ["transcripts"], storage.REMOVE_DAYS)
            plan.append(plan_item("transcripts", f"remove its transcripts older than {storage.REMOVE_DAYS} days, for "
                                  "good (never the newest of a conversation)", sum(e["bytes"] for e in old),
                                  ["gc", "--only", "--transcripts", str(storage.REMOVE_DAYS), "--home", name,
                                   "--yes"], item))
        used = seconds(item.get("last_used"))
        size = home_info.get("bytes") or 0
        if size and (full or (used is not None and used <= time.time() - storage.PACK_DAYS * 86400)):
            plan.append(plan_item("pack", "pack its HOME into one archive (unpacked again when it is resumed)"
                                  + ("" if full else f"; unused for more than {storage.PACK_DAYS} days"),
                                  size * storage.PACK_RATIO, ["gc", "--pack", "--home", name, "--yes"], item,
                                  estimate=True))
    if packed and full:
        plan.append(plan_item("unpack", "unpack its HOME now (resume does it by itself; it then takes "
                              f"{statedirs.human(packed.get('bytes') or 0)} again)", 0, ["gc", "--unpack", name], item))
    if not packed and (directory / "home").is_dir():
        found = storage.compact_home(directory / "home", storage.COMPACT_DAYS, dry_run=True)
        if found["files"] or full:
            plan.append(plan_item("compact", f"compact its {found['files']} transcript(s) older than "
                                  f"{storage.COMPACT_DAYS} days ({statedirs.human(found['bytes'])}) in place - read "
                                  "as before; safe while it runs", found["saved"],
                                  ["gc", "--only", "--compact-transcripts", str(storage.COMPACT_DAYS), "--home", name,
                                   "--yes"], item, safe=True, estimate=True, checked=True))
    if full:
        try:
            logs = project_logs(item, storage.LOG_FILE_DAYS, dry_run=True)
        except (OSError, ValueError, RuntimeError):
            logs = {"files": 0, "bytes": 0}
        plan.append(plan_item("logs", f"remove the {logs['files']} log file(s) of its project not written for "
                              f"{storage.LOG_FILE_DAYS} days (never one a running run writes)", logs["bytes"],
                              ["gc", "--only", "--logs-older-than", str(storage.LOG_FILE_DAYS), "--home", name,
                               "--yes"], item, safe=True))
    return plan


def global_plan(measured):
    """The storage check's recommendations beyond the starts (MEASURED: usage()'s answer): what plain gc frees, the
    images a rebuild left without a name, the log folders not written for half a year."""
    storage = module("storage")
    would = measured.get("would_free") or {}
    plan = []

    def part(key):
        return would.get(key) if isinstance(would.get(key), dict) else {}
    due = part("expiry").get("due") or {}
    aged = part("log_days")
    old_logs = aged.get("bytes", 0) if aged.get("found") and not (
        aged.get("removed_from") and (seconds(aged["removed_from"]) or 0) > time.time()) else 0
    pieces = [(part("leftovers").get("bytes", 0), f"the leftovers of {part('leftovers').get('count', 0)} ended "
               "start(s)"), (part("compress").get("saves", 0), "the logs of ended runs compressed"),
              (part("rootfs").get("bytes", 0), "the MCP root file systems no server uses"),
              (part("mcp_archives").get("bytes", 0), f"{part('mcp_archives').get('count', 0)} source archive(s) of "
               "mcp add --build unused for 14 days"),
              (part("podman_leftovers").get("bytes", 0), f"{part('podman_leftovers').get('count', 0)} leftover(s) "
               "of Podman builds and pulls that ended"),
              (old_logs, f"{aged.get('found', 0)} log file(s) older than {aged.get('days')} days (log_days)"),
              (due.get("bytes", 0), f"{due.get('count', 0)} kept start(s) past their expiry, with their HOME")]
    pieces = [(value, text) for value, text in pieces if value]
    if pieces:
        plan.append(plan_item("gc", "what plain gc does: " + "; ".join(text for _, text in pieces),
                              sum(value for value, _ in pieces), ["gc"], safe=True, estimate=True,
                              checked=not due.get("bytes")))
    images = part("images")
    if images.get("bytes"):
        plan.append(plan_item("images", f"remove {images.get('count', 0)} Podman image(s) of sandbox-ai's that a "
                              "rebuild left without a name (never one a container uses)", images["bytes"],
                              ["gc", "--only", "--images"], safe=True, checked=True))
    try:  # a project's older starts beyond its newest KEEP_NEWEST (never ticked: their conversations go with them)
        beyond = prune_projects(entries(True, prune=False), storage.KEEP_NEWEST, KEEP_MIN_AGE_DAYS, dry_run=True)
    except (OSError, ValueError, RuntimeError):
        beyond = []
    if beyond:
        plan.append(plan_item("keep_newest", f"remove {len(beyond)} kept start(s) beyond the newest "
                              f"{storage.KEEP_NEWEST} of their project, unused for {KEEP_MIN_AGE_DAYS} days or more, "
                              "with their HOME - the conversations and memory in it too, for good",
                              sum(item["bytes"] for item in beyond),
                              ["gc", "--only", "--keep-per-project", str(storage.KEEP_NEWEST), "--yes"], safe=True))
    folders = next((entry for entry in would.get("logs_older_than") or []
                    if entry.get("days") == storage.LOG_FOLDER_DAYS), None)
    if folders and folders.get("bytes"):
        plan.append(plan_item("log_folders", f"remove {folders['count']} log folder(s) nothing was written into for "
                              f"{storage.LOG_FOLDER_DAYS} days, with their reports (never one a run logs into)",
                              folders["bytes"], ["gc", "--only", "--logs-older-than", str(storage.LOG_FOLDER_DAYS)],
                              safe=True))
    return plan


def storage_check(name=None, dry_run=False):
    """sandbox-ai gc --check [--home NAME] [--dry-run]: the automatic rules applied (not with DRY_RUN or NAME), what
    sandbox-ai keeps measured, a plan of what can be freed (each: what, how much, the command, safe while starts run),
    each start's size kept in the history and its growth since the check before (not with DRY_RUN or NAME), and the
    notice above the threshold. NAME: the Storage view of that start alone - its HOME by kind, its logs and
    checkpoints, its growth, every action for it."""
    storage = module("storage")
    settings = storage.settings()
    started = time.monotonic()
    view = name is not None
    # (a view of one start applies nothing and lists no rule: the rules are of every start)
    rules = {"settings": {key: settings.get(key) for key in storage.RULES}, "actions": [], "skipped": [],
             "dry_run": True} if view else apply_rules(dry_run=dry_run, settings=settings)
    said = storage.take_unsaid(keep=dry_run or view)
    if view:
        detail = usage_detail(name)
        item = detail["starts"][0]
        entry = start_entries(prune=False).get(item["id"]) or {}
        item = {**entry, **item}
        plan = start_plan(item, full=True) if not item.get("busy") else []
        sizes = {item["id"]: (item["name"], start_size(item))}
        measured = {"detail": detail}
    else:
        measured = usage()
        items = measured["parts"]["starts"]["items"]
        found = start_entries(prune=False)
        plan = []
        for item in items:
            plan += start_plan({**(found.get(item["id"]) or {}), **item})
        plan += global_plan(measured)
        sizes = {item["id"]: (item["name"], item["bytes"]) for item in items}
    checks = storage.history()
    grown = storage.growth(sizes, checks[-1] if checks else None)
    limit = int(settings["storage_growth_gb"] * (1 << 30))  # (GB as sandbox-ai says sizes: GiB)
    grew = sorted(((entry["name"], entry["growth"]) for entry in grown.values()
                   if entry["growth"] is not None and entry["growth"] >= limit), key=lambda pair: -pair[1])
    plan.sort(key=lambda entry: (-entry["bytes"], entry["key"]))
    total = sum(entry["bytes"] for entry in plan)
    threshold = int(settings["storage_threshold_gb"] * (1 << 30))
    now = time.time()  # (one moment: the check's time is the time its sizes are kept under, the next one's "since")
    if not dry_run and not view:
        storage.remember(sizes, now=now)
    actions = said  # (what the rules did before, and now; kept unsaid with DRY_RUN or NAME)
    result = {"time": iso(now), "dry_run": dry_run, "name": name, "settings": settings,
              "plan": plan, "total": total, "threshold": threshold, "above": total >= threshold,
              "growth_limit": limit, "grew": [{"name": n, "bytes": b} for n, b in grew],
              "starts": [{"id": key, **value} for key, value in grown.items()],
              "rules": rules, "said": actions,
              "notice": None if view else storage.notice(total, threshold, grew, actions),
              "seconds": round(time.monotonic() - started, 2)}
    if view:
        result.update(detail=measured["detail"], logs=start_logs(item), checkpoints=start_checkpoints(item),
                      compacted=storage.marked(module("sessions").session_dir(item["id"])),
                      packed=module("sessions").homepack().packed(module("sessions").session_dir(item["id"])))
    else:
        result["scan"] = measured.get("scan")
        if not dry_run:
            storage.remember_check({"time": result["time"], "total": total, "above": result["above"],
                                    "notice": result["notice"]})
    return result


def start_size(item):
    """A start's size for the history: its HOME (or its packed archive)."""
    sessions = module("sessions")
    packed = sessions.homepack().packed(sessions.session_dir(item["id"]))
    return (packed.get("archive_bytes") or 0) if packed else item.get("bytes") or 0


def start_logs(item):
    """{"folder", "bytes", "old_files", "old_bytes", "days"} of the log folder of the start's project (shared with the
    project's other starts)."""
    storage = module("storage")
    try:
        logs = project_logs(item, storage.LOG_FILE_DAYS, dry_run=True)
    except (OSError, ValueError, RuntimeError):
        return {"folder": None, "bytes": 0, "old_files": 0, "old_bytes": 0, "days": storage.LOG_FILE_DAYS}
    folder = logs["folder"]
    size = module("statedirs").Scan().size(folder) if folder and os.path.isdir(folder) else 0
    return {"folder": folder, "bytes": size, "old_files": logs["files"], "old_bytes": logs["bytes"],
            "days": storage.LOG_FILE_DAYS}


def start_checkpoints(item):
    """{"count", "bytes"} of the workspace checkpoints of the start's project (shared with its other starts)."""
    workspace = item.get("workspace")
    if not isinstance(workspace, str) or not workspace.startswith("/"):
        return {"count": 0, "bytes": 0}
    try:
        checkpoints = module("checkpoints")
        store = checkpoints.store_root() / checkpoints.project_key(os.path.realpath(workspace))
        count = len(checkpoints.listing(project=workspace))
    except (OSError, ValueError, RuntimeError, AttributeError):
        return {"count": 0, "bytes": 0}
    return {"count": count, "bytes": module("statedirs").Scan().size(store) if store.is_dir() else 0}


def show_check(result, out=print, as_json=False, colour=None):
    """gc --check as text: the plan as a table (the biggest first, with the total), the growth, what the rules did."""
    if as_json:
        out(json.dumps(result, indent=2))
        return
    t, statedirs = module("textout"), module("statedirs")
    colour = t.colour_enabled() if colour is None else colour
    size, printable = statedirs.human, launcher_printable
    if result.get("name"):
        detail = result["detail"]["starts"][0]
        t.section(f"Storage of {printable(detail['name'])}: {size(detail['bytes'])}", out, colour,
                  f"{detail.get('state') or '?'}" + (f"; packed into {size(result['packed'].get('archive_bytes'))}"
                                                     if result.get("packed") else ""))
        kinds = ", ".join(f"{statedirs.HOME_KINDS.get(kind, kind)} {size(value)}"
                          for kind, value in sorted(detail.get("kinds", {}).items(), key=lambda pair: -pair[1]))
        out(f"  its HOME by kind: {kinds or '-'}")
        logs, checks = result.get("logs") or {}, result.get("checkpoints") or {}
        out(f"  the logs of its project: {size(logs.get('bytes'))}" + (
            f" ({logs['old_files']} file(s) not written for {logs['days']} days: {size(logs['old_bytes'])})"
            if logs.get("old_files") else ""))
        out(f"  the workspace checkpoints of its project: {checks.get('count', 0)}, {size(checks.get('bytes'))}")
        if result.get("compacted", {}).get("files"):
            out(f"  compacted transcripts: {result['compacted']['files']} ({size(result['compacted']['saved'])} "
                "saved)")
    else:
        t.section(f"What could be freed: {size(result['total'])}", out, colour,
                  f"threshold {size(result['threshold'])}; measured in {result['seconds']:g} s")
    for entry in result["starts"]:
        if entry.get("growth") is not None and result.get("name"):
            out(f"  since the check of {shown_time(entry['since'])} UTC: {'+' if entry['growth'] >= 0 else '-'}"
                f"{size(abs(entry['growth']))}")
    rows = [[str(index), ("about " if entry["estimate"] else "") + size(entry["bytes"]),
             printable(entry["start"] or "-"), "yes" if entry["safe_running"] else "stopped only",
             printable(entry["what"])] for index, entry in enumerate(result["plan"], 1)]
    t.grid(["#", "FREES", "START", "WHILE RUNNING", "WHAT"], rows, right={0, 1}, out=out, colour=colour,
           empty="nothing to free", footer=["", size(result["total"]), "", "", "Total"] if len(rows) > 1 else None)
    if rows:
        out("the command of each (run it to apply it; the app's Optimize… runs those you tick):")
        for index, entry in enumerate(result["plan"], 1):
            out(f"  {index:>2}  {printable(entry['command'])}")
    for entry in result.get("grew") or []:
        out(t.style(f"grew more than {size(result['growth_limit'])} since the last check: {printable(entry['name'])} "
                    f"(+{size(entry['bytes'])})", "warn", colour))
    rules = result.get("rules") or {}
    verb = "would" if rules.get("dry_run") else "did"
    for action in rules.get("actions") or []:
        out(f"storage rule ({verb}): {printable(module('storage').action_text(action))}")
    if not any((rules.get("settings") or {}).values()):  # (a note: debug mode only - quiet on success, R10)
        module("launchlog").load().noter(out)(
            "no storage rules are set (storage_caches_days, storage_compact_days, storage_pack_days, storage_logs_days "
            "in your defaults)")
    for entry in rules.get("skipped") or []:
        out(f"left alone: {printable(entry['name'])}: {printable(entry['reason'])}")
    if result.get("notice"):
        out(t.style(printable(result["notice"]), "warn" if result["above"] else "muted", colour))


def check_offered(result, read=None, terminal=None, run_command=None):
    """gc --check on a terminal: what of the plan of RESULT to do now, asked once - its numbers, a for all, Enter for
    none - and each one chosen run right here, in its order (each shows what it removes and asks itself where it
    does). Its status: the first that failed, 0 when all went; None when nobody was asked or nothing was chosen
    (dead-end round R10: "the command of each (run it to apply it ...)" were lines to copy)."""
    plan = [entry for entry in result.get("plan") or [] if isinstance(entry.get("argv"), list) and entry["argv"]]
    fixes = launcher().FIXES
    if not plan or not (fixes.on_terminal() if terminal is None else terminal):
        return None
    said = fixes.answer(f"free which now ({', '.join(str(n) for n in range(1, len(plan) + 1))}, a: all; Enter: "
                        "none)?", read) or ""
    if said.strip() in ("a", "all", "alle"):
        chosen = plan
    else:
        numbers = [int(word) for word in said.replace(",", " ").split() if word.isdigit()]
        chosen = [plan[number - 1] for number in dict.fromkeys(numbers) if 1 <= number <= len(plan)]
    status = None
    for entry in chosen:
        done = (run_command or fixes.run_one)(["sandbox-ai", *[str(word) for word in entry["argv"]]], True)[0]
        status = done if status in (None, 0) else status
    return status


def confirm(question, yes=False, ask=None):
    """Whether to go ahead: YES, else the human's answer to QUESTION in a terminal (ASK(prompt) in tests). ValueError
    without a terminal: what would go was shown, nothing goes without --yes."""
    if yes:
        return True
    if ask is None:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError("nothing was removed or packed: no terminal to ask in; repeat with --yes (or --dry-run "
                             "to only see it)")
        ask = input
    try:
        answer = ask(f"{question} [y/N] ").strip().lower()
    except EOFError:
        answer = ""
    return answer in ("y", "yes", "j", "ja")


def show_cache_plan(items, verb, out=print, colour=None):
    """The caches (clear_caches' answer) that VERB ("would remove", "removed") as a table, with the total."""
    statedirs, t = module("statedirs"), module("textout")
    size = statedirs.human
    out(f"{verb}:")
    t.grid(["START", "PATH", "SIZE"], [[launcher_printable(item["name"]), item["path"], size(item["bytes"])]
                                        for item in items], right={2}, out=out, colour=colour,
           footer=["Total", "", size(sum(item["bytes"] for item in items))] if len(items) > 1 else None)


def show_pruned(items, verb, out=print, colour=None):
    """The kept starts gc --keep-per-project removes (prune_projects' answer): per project, newest first, with when each
    was last used, its place among the project's starts and its size."""
    statedirs, t = module("statedirs"), module("textout")
    size, printable = statedirs.human, launcher_printable
    out(f"{verb} the kept starts below, with their HOME (the newest of each project stay):")
    t.grid(["PROJECT", "START", "AGENT", "LAST USED", "RANK", "SIZE"],
           [[printable(item.get("workspace") or "-"), printable(item["name"]), printable(item.get("agent") or "-"),
             shown_time(item.get("last_used"))[:16], f"{item['rank']} of {item['of']}", size(item["bytes"])]
            for item in items], right={4, 5}, out=out, colour=colour,
           footer=["Total", "", "", "", "", size(sum(item["bytes"] for item in items))] if len(items) > 1 else None)


def show_home_items(items, verb, out=print, colour=None):
    """KINDS removed (or that would go) of the HOMEs as a table, the biggest first, with the total."""
    t, size = module("textout"), module("statedirs").human
    printable = launcher_printable
    titles = {"build": "build output", "toolchains": "toolchain", "transcripts": "transcripts"}
    rows = [[size(item["bytes"]), printable(item["name"]), titles.get(item["kind"], item["kind"]),
             printable(item["path"]) + (f" ({item['files']} file(s))" if item.get("files") else "")
             + f"  {printable(item['what'])}"] for item in sorted(items, key=lambda item: -item["bytes"])]
    out(f"{verb} in the stopped kept HOMEs ({size(sum(item['bytes'] for item in items))}):")
    t.grid(["SIZE", "START", "KIND", "PATH"], rows, right={0}, out=out, colour=colour,
           footer=[size(sum(item["bytes"] for item in items)), "", "", "Total"] if len(rows) > 1 else None)


def leftover_pods(found, result, dry_run, room=None):
    """The leftover pods of the local Podman (liveness.leftover_pods) into RESULT["pods"], removed unless DRY_RUN; the
    pods that still run although no start of FOUND uses them into RESULT["orphaned_pods"]. Nothing without Podman."""
    liveness = module("liveness")
    in_use = {entry["pod"] for entry in found if isinstance(entry.get("pod"), str)}
    in_use |= {liveness.pod_of({"run": entry["run"]}) for entry in found
               if isinstance(entry.get("run"), str) and entry.get("state") in ("running", "paused", "orphaned")}
    orphans = {}
    records = module("net").running(orphans)
    in_use |= {liveness.pod_of(record_) for record_ in [*records.values(), *orphans.values()]}
    for directory in module("sessions").root().glob("*/session.json"):
        data = read_json(directory)
        if data is not None and isinstance(data.get("pod"), str):
            in_use_live = liveness.pod_live(data["pod"], text(data.get("podman_url")))
            if in_use_live is not False:  # running (or Podman did not say): never a leftover
                in_use.add(data["pod"])
    pods = liveness.leftover_pods(in_use)
    if pods is None:
        return
    names = [name for name, _ in pods]
    result["pods"] = names if dry_run else liveness.remove_pods(names, room=room,
                                                                  stayed=result.setdefault("podman_kept", {}))
    result["orphaned_pods"] = liveness.unknown_live_pods(in_use) or []


def leftover_lends(result, dry_run, room=None):
    """The folders (macOS: and the Podman volumes) of lent VPN tunnels that starts left behind which ended without
    their cleanup (killed, a reboot) into RESULT["lends"] - the runs' names - removed unless DRY_RUN (vpn.py
    lend_leftovers). A run counts as ended only when its launcher holds no lock on its folder, no run of that name is
    registered or orphaned, and Podman lists no running container in its pod; when Podman does not answer it is left
    alone."""
    liveness = module("liveness")
    orphans = {}
    live = set(module("net").running(orphans)) | set(orphans)

    def alive(run):
        if run in live:
            return True
        pod = liveness.pod_of({"run": run})
        return pod is not None and liveness.pod_live(pod) is not False
    try:
        # (the launcher's vpn.py when the launcher is loaded, else a vpn.py that asks for none: the folders of the
        # lent tunnels are looked at and removed without it)
        vpn = launcher().load_vpn_module() if "agent_sandbox" in _modules else module("vpn")
        result["lends"] = vpn.lend_leftovers(
            alive, ["podman"] if sys.platform == "darwin" else None, remove=not dry_run,
            **({} if room is None else {"room": room, "stayed": result.setdefault("podman_kept", {})}))
    except (OSError, ValueError) as exc:
        LOG.warning("starts", "gc: the lent VPN tunnels' leftovers were not looked at", exc)


def leftover_servers(result, dry_run):
    """The MCP servers started for a start that has ended and that no start uses (helpers, a team's board, --mcp
    servers; mcp.unused_reason) into RESULT["servers"] - [{"instance", "why", "stopped"}] - ended unless DRY_RUN. Never
    one a running start (or an orphaned one: its launcher gone, its pod running) reaches, one started on its own
    (sandbox-ai mcp start), one started for a kept start that does not run, or one started or reused within the last
    ten minutes (its start may be preparing still)."""
    result["servers"] = end_unused_servers(dry_run=dry_run)


def leftover_cairn_volumes(result, dry_run, room=None):
    """The Podman volumes of Cairn's relay (macOS) that runs which ended without their cleanup left behind into
    RESULT["cairn_volumes"] - the runs' names - removed unless DRY_RUN (liveness.leftover_cairn_volumes). A run is
    alive while it is registered or orphaned, or Podman lists a running container in its pod or does not answer."""
    liveness = module("liveness")
    orphans = {}
    live = set(module("net").running(orphans)) | set(orphans)

    def alive(run):
        if run in live:
            return True
        return liveness.pod_live(liveness.pod_of({"run": run})) is not False
    result["cairn_volumes"] = liveness.leftover_cairn_volumes(alive, remove=not dry_run, room=room,
                                                              stayed=result.setdefault("podman_kept", {}))


def leftover_service_volumes(result, dry_run, room=None):
    """The kept data volumes (ARTEX's, kept with the session by default; a --service's keep=yes) of starts that are
    gone into RESULT["service_volumes"] - the volumes' names - removed unless DRY_RUN (services.leftover_volumes).
    A start is there while its directory is (sessions.root()); a root that cannot be read removes nothing."""
    import shutil
    if not shutil.which("podman"):
        return
    try:
        root = module("sessions").root()
        keys = {entry.name for entry in root.iterdir()} if root.is_dir() else None
    except (OSError, ValueError) as exc:
        result["skipped"].append({"name": "data volumes", "reason": str(exc)})
        return
    services = module("services")
    result["service_volumes"] = services.leftover_volumes(keys, remove=not dry_run, state=services.state_id(root),
                                                          room=room, stayed=result.setdefault("podman_kept", {}))
    # ARTEX's data whose session is gone stays (its findings: the human removes it), but it is said, so that the
    # disk does not fill unnoticed: sandbox-ai artex data list | delete.
    if keys is not None:
        sessions = module("sessions")
        kept = [entry["volume"] for entry in services.artex_volumes(state=services.state_id(root))
                if entry["key"] not in keys or (root / entry["key"] / "session.json").exists()
                and sessions.artex_volume_session(entry) is None]  # (an earlier session's of that key)
        sizes = services.volume_sizes(kept) if kept else {}
        result["artex_data_kept"] = kept
        result["artex_data_bytes"] = sum(size for size in sizes.values() if size is not None)
        result["artex_data_sized"] = all(sizes.get(volume) is not None for volume in kept)


def leftover_remote_mounts(result, dry_run):
    """The remote folders (sshfs://) that runs which ended left mounted on this host (a killed launcher) into
    RESULT["remote_mounts"] ([{"run", "source", "point", "left"}]), unmounted unless DRY_RUN (remotefs.stale: only
    of runs no longer registered whose launcher is gone; nothing in them is ever deleted)."""
    try:
        found = module("remotefs").stale(module("net").run_dirs(), dry_run=dry_run)
    except (OSError, ValueError) as exc:
        result["skipped"].append({"name": "remote folders", "reason": str(exc)})
        return
    result["remote_mounts"] = [{"run": run, "source": source, "point": point, "left": why}
                               for run, source, point, why in found]


def disk_full_kept(result):
    """What gc could not remove because the disk is full (Podman cannot even write its lists): {"image": [ref],
    "pod": [name], "volume": [name]} - empty lists where nothing stayed for it."""
    statedirs = module("statedirs")
    kept = {"image": [ref for ref, why in (result.get("images_kept") or {}).items() if statedirs.disk_full(why)],
            "pod": [], "volume": []}
    for what, why in (result.get("podman_kept") or {}).items():
        kind, _, name = str(what).partition(" ")
        if statedirs.disk_full(why) and kind in kept:
            kept[kind].append(name)
    return kept


def show_disk_full(result, out=print, colour=None):
    """A full disk that kept Podman from removing images (pods, volumes), said once, first (the error; what was freed
    to make room below it) - not once per image."""
    statedirs, t = module("statedirs"), module("textout")
    kept = disk_full_kept(result)
    if not any(kept.values()):
        return
    room = result.get("disk_full") or {}
    size = statedirs.human
    where = room.get("where")
    disk = f" ({launcher_printable(where)}: {size(room.get('free') or 0)} free)" if where else ""
    what = ", ".join(f"{len(names)} {kind}(s)" for kind, names in kept.items() if names)
    out(t.style(f"error: the disk is full{disk} - Podman cannot even write its lists: {what} not removed", "error",
                t.colour_enabled() if colour is None else colour))
    for item in room.get("items") or []:
        out(f"  freed first: {item['what']} ({size(item['bytes'])})")
    if not room.get("items"):
        out("  nothing here could be freed without Podman: remove files of your own on that disk, then run this "
            "again (sandbox-ai gc --usage: what sandbox-ai keeps there)")
    elif room.get("still_full"):
        out("  still not enough room: remove files of your own on that disk, then run this again")


def show_gc(result, out=print, as_json=False, colour=None):
    """What gc did (or would do: --dry-run), one line per action; what it left alone in the warning colour."""
    if as_json:
        out(json.dumps(result, indent=2))
        return
    t = module("textout")
    colour = t.colour_enabled() if colour is None else colour
    said = out

    def out(line):  # (a line of what was left alone: yellow on a terminal - cli-tables review 2026-12-30)
        said(t.style(line, "warn", colour) if line.startswith(("left alone", "left as it was")) else line)
    printable = launcher_printable
    verb = "would remove" if result["dry_run"] else "removed"
    show_disk_full(result, said, colour)
    for name in result["leftovers"]:
        out(f"{verb} the leftovers of {printable(name)} (ended; its HOME was not kept)")
    for entry in result["removed"]:
        out(f"{verb} the kept start {printable(entry['name'])} with its HOME (last used "
            f"{shown_time(entry.get('last_used'))} UTC" + (f"; unused for more than {DEFAULT_KEEP_DAYS} days, the "
                                                         "default expiry" if entry.get("expiry") == "default" else "")
            + ")")
    if result.get("pruned"):
        show_pruned(result["pruned"], verb, out)
    for entry in result.get("expiring") or []:
        out(f"the kept start {printable(entry['name'])} (last used {shown_time(entry.get('last_used'))} UTC) will be "
            f"removed from {shown_time(entry.get('removed_from'))} UTC on")
    expiry = result.get("expiry") or {}
    if expiry.get("origin") == "default" and (result.get("expiring") or any(
            entry.get("expiry") == "default" for entry in result["removed"])):
        out(f"kept starts unused for more than {DEFAULT_KEEP_DAYS} days are removed with their HOME by gc and its daily "
            f"pass, {EXPIRY_GRACE} days after this was first said (the default: there is no keep_days in your "
            f"defaults); to keep them: resume them, or switch it off with: {EXPIRY_OFF}")
    if result["histories"]:
        out(f"{verb} the history of {', '.join(printable(name) for name in result['histories'])}")
    if result.get("pods"):
        out(f"{verb} {len(result['pods'])} Podman pod(s) of ended runs: {', '.join(map(printable, result['pods']))}")
    if result.get("lends"):
        out(f"{verb} what {len(result['lends'])} ended run(s) left of their lent VPN tunnel: "
            f"{', '.join(map(printable, result['lends']))}")
    for item in result.get("servers") or []:
        if item.get("stopped") or result["dry_run"]:
            out(f"{verb} the MCP server {printable(item['instance'])}: {printable(item['why'])}")
        else:
            out(f"left alone: the MCP server {printable(item['instance'])} ({printable(item['why'])}) could not be "
                f"stopped; sandbox-ai mcp stop {printable(item['instance'])}")
    if result.get("cairn_volumes"):
        out(f"{verb} the Cairn relay volume of {len(result['cairn_volumes'])} ended run(s): "
            f"{', '.join(map(printable, result['cairn_volumes']))}")
    if result.get("artex_data_kept"):
        size = statedirs_human(result.get("artex_data_bytes") or 0) if result.get("artex_data_sized") else \
            f"at least {statedirs_human(result.get('artex_data_bytes') or 0)}" if result.get("artex_data_bytes") else \
            "size unknown"
        out(f"left alone: {len(result['artex_data_kept'])} volume(s) of ARTEX's data (findings) whose session was "
            f"deleted ({size} in all): {', '.join(map(printable, result['artex_data_kept']))}; see them: sandbox-ai "
            "artex data list; remove one: sandbox-ai artex data delete VOLUME")
    if result.get("service_volumes"):
        out(f"{verb} {len(result['service_volumes'])} data volume(s) of starts that are gone: "
            f"{', '.join(map(printable, result['service_volumes']))}")
    for item in result.get("remote_mounts") or []:
        if item.get("left"):
            out(f"left alone: the remote folder {printable(item.get('source') or item['point'])} of the ended run "
                f"{printable(item['run'])} could not be unmounted ({printable(item['left'])})")
        else:
            out(f"{'would unmount' if result['dry_run'] else 'unmounted'} the remote folder "
                f"{printable(item.get('source') or item['point'])} of the ended run {printable(item['run'])}")
    size = module("statedirs").human
    if result.get("caches"):
        out(f"{verb} the download caches in the kept HOMEs ({size(sum(e['bytes'] for e in result['caches']))}): "
            + ", ".join(f"{printable(e['name'])} {printable(e['path'])}" for e in result["caches"][:10])
            + (f" and {len(result['caches']) - 10} more" if len(result["caches"]) > 10 else ""))
    if result.get("images") and result.get("image_level", "unnamed") == "unnamed":
        out(f"{verb} {len(result['images'])} image(s) of sandbox-ai's that a rebuild left without a name: "
            + ", ".join(map(printable, result["images"])))
    elif result.get("images"):
        gone = set(result["images"])
        show_image_plan([image for image in result.get("image_plan") or []
                         if gone & set(image["names"] or [image["id"]])], verb, out)
    if result.get("home_items"):
        show_home_items(result["home_items"], verb, out)
    for item in result.get("transcripts") or []:
        if item["files"]:
            out(f"{'would compact' if result['dry_run'] else 'compacted'} {item['files']} transcript(s) of "
                f"{printable(item['name'])} in place ({size(item['bytes'])}; "
                + ("about " if result["dry_run"] else "") + f"{size(item['saved'])} freed; read as before)")
        for error in item.get("errors", [])[:5]:
            out(f"left as it was: {printable(item['name'])}: {printable(error['path'])}: {printable(error['reason'])}")
    for item in result.get("project_logs") or []:
        out(f"{verb} {len(item['removed']) if item['removed'] else item['files']} log file(s) of the project of "
            f"{printable(item['name'])} ({size(item['bytes'])}; {printable(item['folder'])})")
    rules = result.get("rules") or {}
    for action in rules.get("actions") or []:
        out(f"storage rule: {'would ' if result['dry_run'] else ''}{printable(module('storage').action_text(action))}")
    statedirs = module("statedirs")
    for ident, why in (result.get("images_kept") or {}).items():
        if not statedirs.disk_full(why):  # (a full disk: said once, show_disk_full)
            out(f"left alone: the image {printable(ident)}: {printable(why)}")
    for item in result.get("log_folders") or []:
        project = item.get("project")
        out(f"{verb} the log folder {printable(item['name'])} ({size(item['bytes'])}; last written "
            f"{shown_time(item.get('last_written'))} UTC" + (f"; its project {printable(project)}"
                                                              + (" is gone" if item.get("project_gone") else "")
                                                              if project else "") + ")")
    for item in result.get("rootfs") or []:
        out(f"{verb} the MCP root file system {printable(item['sha256'][:12])} ({size(item['bytes'])}; no MCP server "
            "uses it: unpacked again from its checked archive when one does)")
    mcp_logs = result.get("mcp_logs") or {}
    if mcp_logs.get("rotated") or mcp_logs.get("compressed") or mcp_logs.get("approvals"):
        done = "would compress" if result["dry_run"] else "compressed"
        out(f"{done} {len(mcp_logs.get('rotated') or []) + len(mcp_logs.get('compressed') or [])} of the MCP servers' "
            "logs (their older parts, beside them)" + (f"; {verb} {mcp_logs['approvals']} decided approval(s) older "
                                                       "than 30 days" if mcp_logs.get("approvals") else ""))
    for error in (mcp_logs.get("errors") or [])[:5]:
        out(f"left as it was: {printable(error)}")
    compacted = result.get("compacted") or {}
    if compacted.get("compressed") or compacted.get("split"):
        done = "would compress" if result["dry_run"] else "compressed"
        out(f"{done} {len(compacted['compressed'])} log(s) of ended runs"
            + (f" and the older part of {len(compacted['split'])} large shared log(s)" if compacted["split"] else "")
            + f" ({size(compacted['bytes'])}" + ("" if result["dry_run"] else f"; {size(compacted['saved'])} freed")
            + ")" + ("; the rest the next time (it ran out of time)" if compacted.get("unfinished") else ""))
    if compacted.get("dropped"):
        out(f"removed {len(compacted['dropped'])} of the oldest logs (over their limit per log folder)")
    for error in (compacted.get("errors") or [])[:10]:
        out(f"left as it was: {printable(error)}")
    aged = result.get("log_days") or {}
    if aged.get("removed"):
        out(f"removed {len(aged['removed'])} log file(s) older than {aged['days']} days ({size(aged['freed'])}; "
            + ("log_days in your defaults)" if aged["origin"] == "log_days" else f"the default; switch it off: "
                                                                                f"{LOG_DAYS_OFF})"))
    elif aged.get("found"):
        when = aged.get("removed_from")
        waits = when is not None and (seconds(when) or 0) > time.time()  # the default's grace
        out(("from " + shown_time(when) + " UTC on, gc and its daily pass remove " if waits else "would remove ")
            + f"{aged['found']} log file(s) older than {aged['days']} days ({size(aged['bytes'])}; "
            + ("log_days in your defaults)" if aged["origin"] == "log_days" else
               f"the default age limit of the logs; switch it off: {LOG_DAYS_OFF})"))
    for error in (aged.get("errors") or [])[:5]:
        out(f"left as it was: {printable(error)}")
    archives = result.get("mcp_archives") or {}
    if archives.get("found"):
        out(("would remove" if result["dry_run"] else "removed")
            + f" {len(archives['removed']) if not result['dry_run'] else archives['found']} source archive(s) of mcp "
            f"add --build unused for {archives['days']} days ("
            + size(archives["freed"] if not result["dry_run"] else archives["bytes"]) + ")")
    for error in (archives.get("errors") or [])[:5]:
        out(f"left as it was: {printable(error)}")
    leftovers = result.get("podman_leftovers") or {}
    if leftovers.get("found"):
        out(("would remove" if result["dry_run"] else "removed")
            + f" {leftovers['found'] if result['dry_run'] else len(leftovers['removed'])} leftover(s) of Podman builds "
            "and pulls that ended (" + size(leftovers["bytes"] if result["dry_run"] else leftovers["freed"]) + ")")
    for error in (leftovers.get("errors") or [])[:5]:
        out(f"left as it was: {printable(error)}")
    for item in result.get("checkpoints") or []:
        if item.get("error"):
            out(f"left as it was: the checkpoints of {printable(item.get('project') or item['store'])}: "
                f"{printable(item['error'])}")
        elif item.get("removed"):
            out(f"{verb} {len(item['removed'])} checkpoint(s) of {printable(item.get('project') or item['store'])} "
                f"beyond their limits ({size(item.get('freed') or 0)}; checkpoint_days, checkpoint_count, "
                "checkpoint_gb in your defaults)")
    for pod in result.get("orphaned_pods") or []:
        out(f"left alone: the Podman pod {printable(pod)} still runs, but no start uses it (its launcher is gone); end "
            f"it with: sandbox-ai stop {printable(pod)}")
    for entry in result["skipped"]:
        out(f"left alone: {printable(entry['name'])}: {printable(entry['reason'])}")
    for directory in result["damaged"]:
        out(f"left alone: {printable(directory)} is damaged (no readable session.json); remove it by hand")
    if not (result["leftovers"] or result["removed"] or result["histories"] or result.get("pods")
            or result.get("pruned") or any(disk_full_kept(result).values())
            or result.get("lends") or result.get("servers") or result.get("cairn_volumes") or result.get("service_volumes")
            or result.get("caches")
            or result.get("images")
            or result.get("home_items") or result.get("transcripts") or result.get("project_logs")
            or (result.get("rules") or {}).get("actions")
            or result.get("remote_mounts")
            or result.get("log_folders") or result.get("expiring") or result.get("rootfs")
            or result.get("checkpoints") or archives.get("found")
            or mcp_logs.get("rotated") or mcp_logs.get("compressed") or mcp_logs.get("approvals")
            or compacted.get("compressed") or compacted.get("split") or compacted.get("dropped")):
        never = (result.get("expiry") or {}).get("origin") in ("off", "invalid") and result["days"] is None
        out(module("textout").style("nothing to remove" + (  # (muted, as every empty list: review R4)
            "; kept starts never expire (keep_days 0 in your defaults): --older-than DAYS removes those unused for that "
            "long" if never else ""), "muted", colour))


def usage(days=None, logs_days=None):
    """sandbox-ai gc --usage: statedirs.usage of this account's state, with what gc would free ("would_free"): the
    leftovers, the stopped kept starts unused for DAYS (else keep_days) and for 7, 30 and 90 days, the logs gc
    compresses, the log folders not written for LOGS_DAYS and 30, 90 and 180 days (gc --logs-older-than), the caches
    gc --caches empties and the images of sandbox-ai's that a rebuild left without a name."""
    statedirs = module("statedirs")
    podman = statedirs.podman_asked(images_wanted())  # (Podman's answers come while the folders are measured)
    found = start_entries(prune=False)
    live, orphans = {}, {}
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        live = module("net").running(orphans)
    busy = None
    with contextlib.suppress(OSError, ValueError, RuntimeError):
        busy = [record["log_dir"] for record in registered_runs().values() if isinstance(record.get("log_dir"), str)]
    result = statedirs.usage(found, set(live) | set(orphans), podman=False, busy_dirs=busy,
                             aged_before=log_days_cutoff())
    result["podman"], groups = podman()
    items = result["parts"]["starts"]["items"]
    packs = module("sessions").homepack()
    for item in items:  # a HOME gc --pack packed: its archive (in the start's size), what it held
        record = packs.packed(module("sessions").session_dir(item["id"]))
        item["packed"] = {key: record.get(key) for key in ("archive", "archive_bytes", "bytes", "created")} \
            if record else None
    stopped_kept = [item for item in items if item.get("state") == "stopped" and item.get("keep")]
    leftovers = [item for item in items if item.get("state") == "stopped" and item.get("keep") is False]
    chosen = days if days is not None else keep_days()
    older = []
    for limit in sorted({7, 30, 90} | ({chosen} if chosen is not None else set())):
        cutoff = time.time() - limit * 86400
        old = [item for item in stopped_kept if (seconds(item.get("last_used")) or cutoff + 1) <= cutoff]
        older.append({"days": limit, "count": len(old), "bytes": sum(item["bytes"] for item in old),
                      "chosen": limit == chosen})
    logs = result["parts"]["logs"]
    old_logs = []
    wanted = sorted({30, 90, 180} | ({logs_days} if logs_days is not None else set()))
    try:
        found_logs = old_log_folders(wanted[0])
    except (OSError, ValueError, RuntimeError):
        found_logs = None  # which runs still run could not be told: nothing said
    for limit in wanted if found_logs is not None else []:
        cutoff = iso(time.time() - limit * 86400)
        old = [item for item in found_logs if item["last_written"] < cutoff]
        old_logs.append({"days": limit, "count": len(old), "bytes": sum(item["bytes"] for item in old),
                         "chosen": limit == logs_days, "folders": [item["name"] for item in old][:statedirs.TOP]})
    dangling = (result.get("podman") or {}).get("dangling") or {}
    if groups:
        result["podman"]["groups"] = groups
    # the kept starts' expiry as it is set: keep_days, the default (announced here the first time it has any), or off
    expiry_days, expiry_origin = expiry_setting()
    expiry = {"days": expiry_days, "origin": expiry_origin, "off": EXPIRY_OFF, "count": 0, "bytes": 0, "names": [],
              "noticed": None, "removed_from": None}
    if expiry_origin == "default":
        expiring = expiring_by_default([{**item, "kind": "session"} for item in items])
        noticed = expiry_noticed(expiring)
        expiry.update(count=len(expiring), bytes=sum(item["bytes"] for item in expiring),
                      names=[item["name"] for item in expiring][:statedirs.TOP],
                      noticed=iso(noticed) if noticed is not None else None,
                      removed_from=iso(noticed + EXPIRY_GRACE * 86400) if noticed is not None else None)
    elif expiry_origin == "keep_days":
        cutoff = time.time() - expiry_days * 86400
        old = [item for item in stopped_kept if (seconds(item.get("last_used")) or cutoff + 1) <= cutoff]
        expiry.update(count=len(old), bytes=sum(item["bytes"] for item in old),
                      names=[item["name"] for item in old][:statedirs.TOP])
    # what plain gc removes of the kept starts now: keep_days' expired ones, or the default's once its grace is over
    when = time.time()
    if expiry_origin == "keep_days":
        due = [item for item in stopped_kept if (seconds(item.get("last_used")) or when) <= when - expiry_days * 86400]
    elif expiry_origin == "default" and expiry.get("removed_from") and seconds(expiry["removed_from"]) <= when:
        due = expiring_by_default([{**item, "kind": "session"} for item in items], when)
    else:
        due = []
    expiry["due"] = {"count": len(due), "bytes": sum(item["bytes"] for item in due),
                     "caches": sum(sum(item["home"]["caches"].values()) for item in due)}
    for item in items:
        item["expires"], item["expires_why"] = start_expiry(item, expiry, when)
    compress = logs["compressible"] + logs["splittable"]
    compress_kinds = logs.get("compress_kinds") or {}
    cutoff = when - PACK_DAYS * 86400
    to_pack = [item for item in stopped_kept if not item.get("packed") and item["home"]["bytes"]
               and (seconds(item.get("last_used")) or when) <= cutoff]
    result["would_free"] = {
        "pack": {"days": PACK_DAYS, "count": len(to_pack), "bytes": sum(item["home"]["bytes"] for item in to_pack)},
        "expiry": expiry,
        "leftovers": {"count": len(leftovers), "bytes": sum(item["bytes"] for item in leftovers)},
        "older_than": older,
        # what compressing saves, per kind as measured on a sample of each (statedirs.compression_ratio)
        "compress": {"bytes": compress, "saves": sum(entry["saves"] for entry in compress_kinds.values()),
                     "kinds": compress_kinds},
        "logs_older_than": old_logs,
        # the logs' age limit (log_days): what plain gc removes, or from when (the default's grace)
        "log_days": expire_logs(dry_run=True),
        # the source archives of mcp add --build that plain gc removes (unused for 14 days)
        "mcp_archives": build_archives_usage(),
        # the leftovers of Podman builds and pulls that ended, which plain gc removes
        "podman_leftovers": podman_leftovers_usage(),
        "rootfs": rootfs_usage(),
        "caches": {"count": sum(1 for item in stopped_kept if item["home"]["caches"]),
                   "bytes": sum(sum(item["home"]["caches"].values()) for item in stopped_kept)},
        # (what removing them frees, where Podman says it; their sizes count the layers they share)
        "images": {"count": groups["groups"]["sandbox_unnamed"]["count"],
                   "bytes": groups["groups"]["sandbox_unnamed"]["bytes"]} if groups else
        {"count": dangling.get("total", 0), "bytes": dangling.get("bytes", 0)},
        # gc --images=old and =prune: what each frees beyond the level before it
        "images_levels": {level: {"count": sum(groups["groups"][g]["count"] for g in kinds_),
                                  "bytes": sum(groups["groups"][g]["bytes"] for g in kinds_)}
                          for level, kinds_ in module("statedirs").IMAGE_LEVELS.items()} if groups else None}
    by_part = free_by_part(result["would_free"])
    result["would_free"]["total"] = {"bytes": sum(by_part.values()), "command": "sandbox-ai gc --caches --images",
                                     "by_part": by_part}
    result["summary"] = usage_summary(result)
    return result


PACK_DAYS = 30  # gc --usage names what gc --pack --older-than 30 would pack


def podman_leftovers_usage():
    """{"count", "bytes"} of the leftovers of Podman builds and pulls that plain gc removes."""
    try:
        found = module("statedirs").podman_leftovers()
    except (OSError, ValueError, RuntimeError):
        found = []
    return {"count": len(found), "bytes": sum(item["bytes"] for item in found)}


def build_archives_usage():
    """{"count", "bytes", "days"} of the source archives of mcp add --build that plain gc removes."""
    statedirs = module("statedirs")
    try:
        found = statedirs.old_build_archives()
    except OSError:
        found = []
    return {"count": len(found), "bytes": sum(item["bytes"] for item in found), "days": statedirs.BUILD_ARCHIVE_DAYS}


def start_expiry(item, expiry, when=None):
    """(when, why) a start of gc --usage goes: why "keep_days" or "default" (when: an ISO time, the earliest gc removes
    it), "never" (keep_days 0, or a broken value), "leftover" (ended without keeping its HOME: the next gc), or
    "in use" (it runs, is paused or orphaned); when None but for keep_days and default."""
    when = time.time() if when is None else when
    if item.get("state") != "stopped":
        return None, "in use"
    if not item.get("keep"):
        return None, "leftover"
    origin, days = expiry.get("origin"), expiry.get("days")
    used = seconds(item.get("last_used"))
    if origin not in ("keep_days", "default") or not days or used is None:
        return None, "never"
    goes = used + days * 86400
    if origin == "default":  # never before the grace after its notice is over
        goes = max(goes, seconds(expiry.get("removed_from")) or when + EXPIRY_GRACE * 86400)
    return iso(goes), origin


def free_by_part(would):
    """What `sandbox-ai gc --caches --images` frees of each part of gc --usage (WOULD: its "would_free"), counted once:
    a start that goes is not counted again for its caches; the logs' by what compressing saves."""
    def entry(key):
        value = would.get(key)
        return value if isinstance(value, dict) else {}
    due = entry("expiry").get("due") if isinstance(entry("expiry").get("due"), dict) else {}
    starts_ = entry("leftovers").get("bytes", 0) + due.get("bytes", 0) + \
        max(0, entry("caches").get("bytes", 0) - due.get("caches", 0))
    aged = entry("log_days")
    old_logs = aged.get("bytes", 0) if aged.get("found") and not (
        aged.get("removed_from") and (seconds(aged["removed_from"]) or 0) > time.time()) else 0
    return {"starts": starts_, "logs": entry("compress").get("saves", 0) + old_logs,
            "data": entry("rootfs").get("bytes", 0),
            "cache": entry("mcp_archives").get("bytes", 0) + entry("podman_leftovers").get("bytes", 0),
            "podman_images": entry("images").get("bytes", 0)}


USAGE_TITLES = {"starts": "Starts (kept HOMEs)", "logs": "Logs", "mcp": "MCP servers", "history": "Histories",
                "checkpoints": "Workspace checkpoints",
                "launcher_log": "launcher.log", "state_other": "Other state", "data": "Data", "cache": "Cache",
                "config": "Configuration", "runtime": "Run directories", "podman_images": "Podman images",
                "podman_volumes": "Podman volumes", "podman_containers": "Podman containers"}


def usage_summary(result):
    """The overview of gc --usage: {"rows": [{"key", "title", "bytes", "share" (% of the whole), "reclaimable" (what
    sandbox-ai gc --caches --images frees of it), "how"}] biggest first, empty parts left out; "total" (sandbox-ai's
    folders and Podman's images, volumes and containers), "reclaimable"}."""
    size = module("statedirs").human
    parts = result.get("parts") or {}
    would = result.get("would_free") or {}
    by_part = (would.get("total") or {}).get("by_part") or free_by_part(would)
    found = [(key, (value or {}).get("bytes") or 0) for key, value in parts.items()]
    podman = result.get("podman") or {}
    for kind in ("images", "volumes", "containers"):
        if isinstance(podman.get(kind), dict) and podman[kind].get("bytes") is not None:
            found.append((f"podman_{kind}", podman[kind]["bytes"]))
    total = sum(value for _, value in found)

    def how(key):
        if key == "starts":
            older = next((entry for entry in would.get("older_than") or [] if entry.get("days") == 7), None)
            return "sandbox-ai gc --caches" + (f"; --older-than 7 frees {size(older['bytes'])}"
                                               if older and older.get("bytes") else "")
        if key == "logs":
            older = [entry for entry in would.get("logs_older_than") or [] if entry.get("count")]
            return "sandbox-ai gc (compresses ended runs' logs)" + (
                f"; --logs-older-than {older[-1]['days']} frees {size(older[-1]['bytes'])}" if older else "")
        if key == "data" and by_part.get("data"):
            return "sandbox-ai gc (MCP root file systems no server uses)"
        if key.startswith("podman_"):
            kind = key[len("podman_"):]
            unused = (podman.get(kind) or {}).get("reclaimable")
            counted = f"Podman counts {size(unused)} reclaimable" if unused else ""
            if kind == "images":
                levels = would.get("images_levels") or {}
                more = (levels.get("old") or {}).get("bytes", 0) - (levels.get("unnamed") or {}).get("bytes", 0)
                return "sandbox-ai gc --images (sandbox-ai's images a rebuild left without a name)" + (
                    f"; --images=old frees {size(more)} more" if more > 0 else "") + (
                    f"; {counted}: every image no container uses, every software's - see Podman below"
                    if counted else "")
            prune = {"volumes": "podman volume prune", "containers": "podman container prune"}[kind]
            return f"{counted}: {prune} (every software's)" if counted else "-"
        return "-"
    rows = [{"key": key, "title": USAGE_TITLES.get(key, key), "bytes": value,
             "share": round(value * 100 / total, 1) if total else 0.0, "reclaimable": by_part.get(key, 0),
             "how": how(key)} for key, value in found if value]
    rows.sort(key=lambda row: (-row["bytes"], row["key"]))
    return {"rows": rows, "total": total, "reclaimable": sum(row["reclaimable"] for row in rows)}


def home_entry(name, found):
    """The start NAME (a name or id) of FOUND (start_entries) whose HOME is kept, as (id, entry)."""
    shown = launcher_printable(str(name))
    for key in ("name", "id"):
        matches = [(ident, entry) for ident, entry in found.items() if entry.get(key) == name]
        if len(matches) > 1:
            raise ValueError(f"several starts are named {shown}; name one by its id: "
                             + ", ".join(launcher_printable(ident) for ident, _ in matches))
        if matches:
            return matches[0]
    raise ValueError(f"no start named {shown} keeps a HOME here (see: sandbox-ai list)")


def usage_detail(name=None, scan=None):
    """sandbox-ai gc --usage --detail [NAME]: what is in the HOME of the start NAME (else of every start), by kind
    (statedirs.home_detail) - each read under its start's lock (one a command starts, stops or changes meanwhile is
    named "busy" and not read), never following a link, within the time budget of one measurement. {"starts":
    [{"id", "name", "state", "keep", "last_used", "busy", and home_detail's fields}] the biggest first, "kinds",
    "scan"}."""
    statedirs, sessions = module("statedirs"), module("sessions")
    scan = scan or statedirs.Scan()
    started = time.monotonic()
    found = start_entries(prune=False)
    chosen = [home_entry(name, found)] if name else sorted(found.items())
    homes = []
    for key, entry in chosen:
        item = {"id": key, "name": entry.get("name") or key, "state": entry.get("state"), "keep": entry.get("keep"),
                "agent": entry.get("agent"), "last_used": entry.get("last_used"), "busy": None,
                "bytes": 0, "kinds": {}, "items": [], "other": [], "biggest": [], "caches": {}, "models": {}}
        if scan.spent():
            item["busy"] = "not measured: the measurement ran out of time"
        else:
            try:
                with sessions.session_lock(key):
                    item.update(statedirs.home_detail(scan, sessions.session_dir(key) / "home"))
            except ValueError as exc:  # another command holds it: it is being started, stopped or changed
                item["busy"] = str(exc)
        homes.append(item)
    homes.sort(key=lambda item: (-item["bytes"], item["name"]))
    kinds = {kind: sum(item["kinds"].get(kind, 0) for item in homes) for kind in statedirs.HOME_KINDS}
    return {"name": name, "starts": homes, "kinds": {kind: value for kind, value in kinds.items() if value},
            "titles": dict(statedirs.HOME_KINDS),
            "scan": {"seconds": round(time.monotonic() - started, 2), "partial": scan.partial,
                     "unreadable": scan.unreadable}}


def show_usage_detail(result, out=print, as_json=False, colour=None):
    """gc --usage --detail as text: for one start its HOME by kind and the biggest items of each; for all of them one
    row per start with its size by kind, and the total."""
    if as_json:
        out(json.dumps(result, indent=2))
        return
    statedirs, t = module("statedirs"), module("textout")
    colour = t.colour_enabled() if colour is None else colour
    size, printable = statedirs.human, launcher_printable
    titles, scan = statedirs.HOME_KINDS, result["scan"]

    def big(value):
        return t.style(size(value), "bold", colour) if (value or 0) >= 1 << 30 else size(value) if value else "-"
    homes = result["starts"]
    if scan["partial"]:
        out(t.style("partial: the measurement ran out of time; the sizes are at least these", "warn", colour))
    if scan["unreadable"]:
        out(t.style(f"{scan['unreadable']} folder(s) could not be read (not counted)", "warn", colour))
    if not result.get("name"):
        total = sum(item["bytes"] for item in homes)
        t.section(f"The HOMEs by kind: {size(total)} in {len(homes)} start(s)", out, colour,
                  f"measured in {scan['seconds']:g} s; one in depth: sandbox-ai gc --usage --detail NAME")
        order = [kind for kind in titles if result["kinds"].get(kind)] or ["other"]
        heads = {"caches": "CACHES", "toolchains": "TOOLCHAINS", "agent": "AGENT", "build": "BUILD", "other": "OTHER"}
        rows = [[printable(item["name"]), item.get("state") or "?", big(item["bytes"]),
                 *[big(item["kinds"].get(kind)) for kind in order],
                 printable(item["busy"]) if item["busy"] else next(
                     (f"{printable(entry['path'])} {size(entry['bytes'])}" for entry in sorted(
                         item["items"] + item["other"], key=lambda entry: -entry["bytes"])), "-")]
                for item in homes]
        t.grid(["NAME", "STATE", "SIZE", *[heads[kind] for kind in order], "BIGGEST"], rows,
               right=set(range(2, 3 + len(order))), out=out, colour=colour, empty="no start keeps a HOME here",
               footer=["Total", "", size(total), *[size(result["kinds"].get(kind, 0)) for kind in order], ""]
               if len(rows) > 1 else None)
        for line in t.wrap("; ".join(f"{heads[kind]}: {titles[kind]}" for kind in order), t.width() - 2):
            out(t.style("  " + line, "muted", colour))
        return
    item = homes[0]
    t.section(f"The HOME of {printable(item['name'])}: {size(item['bytes'])}", out, colour,
              f"{item.get('state') or '?'}; measured in {scan['seconds']:g} s")
    if item["busy"]:
        out(t.style(f"  not read: {printable(item['busy'])}", "warn", colour))
        return
    rows = [[titles[kind], big(value), f"{value * 100 / item['bytes']:.1f}%" if item["bytes"] else "-",
             ", ".join(f"{printable(entry['what'])} {size(entry['bytes'])}"
                       for entry in item["items"] if entry["kind"] == kind)[:200] if kind != "other" else
             ", ".join(f"{printable(entry['path'])} {size(entry['bytes'])}" for entry in item["other"][:4])]
            for kind, value in sorted(item["kinds"].items(), key=lambda pair: -pair[1])]
    t.grid(["KIND", "SIZE", "SHARE", "WHAT"], rows, right={1, 2}, out=out, colour=colour, empty="empty",
           footer=["Total", size(item["bytes"]), "100%", ""] if rows else None)
    out("")
    t.section("The biggest items", out, colour)
    entries_ = [(entry["bytes"], titles[entry["kind"]], entry["what"], entry["path"]) for entry in item["items"]]
    entries_ += [(entry["bytes"], titles["other"], ", ".join(
        f"{child['path'].rsplit('/', 1)[-1]} {size(child['bytes'])}" for child in entry.get("biggest") or []) or "-",
                  entry["path"]) for entry in item["other"]]
    entries_.sort(key=lambda row: -row[0])
    t.grid(["SIZE", "KIND", "PATH", "WHAT"], [[big(value), kind, printable(path), printable(what)]
                                              for value, kind, what, path in entries_[:15]],
           right={0}, out=out, colour=colour)
    cleared = sum(item["caches"].values())
    if cleared and item.get("state") == "stopped":
        out(t.style(f"  sandbox-ai gc --caches empties {size(cleared)} of it (the download caches the tools fill "
                    "again)", "muted", colour))


REPORT_KEEPS = (1, 3, 5)  # the report says what gc --keep-per-project N would free for these N


def report(scan=None):
    """sandbox-ai gc --report: where the space of the kept starts is, per project and per start, by what it is
    (state_classes): precious (conversations, memory, settings, logins), the agent's own work, and what the tools make
    again - caches, models, toolchains, build output - plus what lies in a start's folder outside its HOME (a packed
    HOME's archive, its logs). Each HOME read once its start's lock was seen free (one a command holds is "busy" and
    not read; the lock is not held while measuring: a resume or a stop never waits for a report), never following a
    link, within the time budget of one measurement. {"starts": [{"id", "name", "state", "project",
    "last_used", "bytes", "home_bytes", "packed_bytes", "other_bytes", "classes", "items", "busy"}] the biggest
    first, "projects": [{"project", "starts", "bytes", "classes", "regenerable", "overflow": {N: bytes}}], "totals":
    {"bytes", "classes", "regenerable"}, "recommend": [{"what", "bytes", "command"}], "titles", "scan"}."""
    statedirs, sessions = module("statedirs"), module("sessions")
    classes = statedirs.classes()
    scan = scan or statedirs.Scan()
    started = time.monotonic()
    found = start_entries(prune=False)
    homes = []
    for key, entry in sorted(found.items()):
        if entry.get("kind") == "mcp" or not entry.get("keep"):
            continue
        item = {"id": key, "name": entry.get("name") or key, "state": entry.get("state"), "agent": entry.get("agent"),
                "project": entry.get("workspace"), "last_used": entry.get("last_used"), "home": entry.get("home"),
                "bytes": 0, "home_bytes": 0, "packed_bytes": 0, "other_bytes": 0, "classes": {}, "items": [],
                "busy": None}
        homes.append(item)
        if entry.get("home") == "own":
            item["busy"] = "its HOME is your own folder: not measured"
            continue
        if scan.spent():
            item["busy"] = "not measured: the measurement ran out of time"
            continue
        directory = sessions.session_dir(key)
        try:
            with sessions.session_lock(key):
                pass  # (only to see that no command is starting, stopping or changing it: the lock is not held while
                #       measuring, which takes up to the time budget - a resume, a stop or a delete must not wait for it)
        except (OSError, ValueError) as exc:  # another command holds it: it is being started, stopped or changed
            item["busy"] = str(exc)
            continue
        try:
            item["bytes"] = scan.size(directory)
            home = directory / "home"
            if home.is_dir() and not home.is_symlink():
                found_here = classes.breakdown(home, seconds=max(1, int(statedirs.SCAN_SECONDS - (
                    time.monotonic() - started))))
                item.update(home_bytes=found_here["bytes"], classes=found_here["classes"],
                            items=found_here["items"])
                if found_here["partial"]:
                    scan.partial = True
            archive = sum(path.stat().st_size for path in sessions.homepack().archives(directory)
                          if not path.is_symlink())
            item["packed_bytes"] = archive
            item["other_bytes"] = max(0, item["bytes"] - item["home_bytes"] - archive)
        except OSError as exc:  # (it went meanwhile: deleted, packed)
            item["busy"] = str(exc)
    homes.sort(key=lambda item: (-item["bytes"], item["name"]))
    regen = ("caches", "models", "toolchains", "build")
    for item in homes:
        item["regenerable"] = sum(item["classes"].get(name, 0) for name in regen)
    projects = {}
    for item in homes:
        row = projects.setdefault(item["project"] or "", {"project": item["project"] or "", "starts": 0, "bytes": 0,
                                                          "classes": {}, "regenerable": 0, "packed_bytes": 0})
        row["starts"] += 1
        row["bytes"] += item["bytes"]
        row["packed_bytes"] += item["packed_bytes"]
        row["regenerable"] += item["regenerable"]
        for name, value in item["classes"].items():
            row["classes"][name] = row["classes"].get(name, 0) + value
    sizes = {item["id"]: item["bytes"] for item in homes}
    for keep in REPORT_KEEPS:
        for entry in project_overflow(list(found.values()), keep):
            row = projects.get(entry.get("workspace") or "")
            if row is not None:
                row.setdefault("overflow", {}).setdefault(str(keep), 0)
                row["overflow"][str(keep)] += sizes.get(entry["id"], 0)
    totals = {"bytes": sum(item["bytes"] for item in homes), "classes": {}, "packed_bytes": 0, "regenerable": 0}
    for item in homes:
        totals["packed_bytes"] += item["packed_bytes"]
        totals["regenerable"] += item["regenerable"]
        for name, value in item["classes"].items():
            totals["classes"][name] = totals["classes"].get(name, 0) + value
    stopped = [item for item in homes if item["state"] == "stopped"]
    recommend = []
    for name, what, command in (("caches", "the download caches the tools fetch again (pip, uv, npm, Playwright ...)",
                                 "sandbox-ai gc --only --caches"),
                                ("models", "the downloaded models (Hugging Face ...)",
                                 "sandbox-ai gc --only --caches --models"),
                                ("build", "build output (node_modules, __pycache__ ...)",
                                 "sandbox-ai gc --only --build-output"),
                                ("toolchains", "toolchains (rustup, nvm, uv's Pythons ...)",
                                 "sandbox-ai gc --only --toolchains")):
        size = sum(item["classes"].get(name, 0) for item in stopped)
        if size:
            recommend.append({"what": f"{what} of the stopped starts", "bytes": size, "command": command})
    for row in sorted(projects.values(), key=lambda row: -row["bytes"]):
        row["overflow"] = row.get("overflow", {})
    keep = REPORT_KEEPS[1]
    older = sum(row["overflow"].get(str(keep), 0) for row in projects.values())
    if older:
        recommend.append({"what": f"the starts of a project beyond its newest {keep}, unused for {KEEP_MIN_AGE_DAYS} "
                                  "days or more (with their HOME, conversations included)", "bytes": older,
                          "command": f"sandbox-ai gc --only --keep-per-project {keep}"})
    return {"starts": homes, "projects": sorted(projects.values(), key=lambda row: -row["bytes"]), "totals": totals,
            "recommend": recommend, "titles": dict(classes.TITLES), "min_age_days": KEEP_MIN_AGE_DAYS,
            "scan": {"seconds": round(time.monotonic() - started, 2), "partial": scan.partial,
                     "unreadable": scan.unreadable}}


def show_report(result, out=print, as_json=False, colour=None):
    """gc --report as text: the totals by class, a table per project, a table per start, and what could be freed."""
    if as_json:
        out(json.dumps(result, indent=2))
        return
    statedirs, t = module("statedirs"), module("textout")
    colour = t.colour_enabled() if colour is None else colour
    size, printable = statedirs.human, launcher_printable
    scan, totals, titles = result["scan"], result["totals"], result["titles"]

    def big(value):
        return t.style(size(value), "bold", colour) if (value or 0) >= 1 << 30 else size(value) if value else "-"
    if scan["partial"]:
        out(t.style("partial: the measurement ran out of time; the sizes are at least these", "warn", colour))
    t.section(f"What the kept starts hold: {size(totals['bytes'])} in {len(result['starts'])} start(s)", out, colour,
              f"measured in {scan['seconds']:g} s; precious: never removed by gc; the rest is made again by the tools")
    rows = [[name, big(totals["classes"].get(name, 0)),
             f"{totals['classes'].get(name, 0) * 100 / totals['bytes']:.1f}%" if totals["bytes"] else "-",
             printable(titles.get(name, ""))]
            for name in ("precious", "work", "caches", "models", "toolchains", "build")]
    rows.append(["packed", big(totals.get("packed_bytes", 0)),
                 f"{totals.get('packed_bytes', 0) * 100 / totals['bytes']:.1f}%" if totals["bytes"] else "-",
                 "packed HOMEs (gc --pack): archives"])
    t.grid(["CLASS", "SIZE", "SHARE", "WHAT"], rows, right={1, 2}, out=out, colour=colour,
           footer=["Total", size(totals["bytes"]), "100%", ""] if totals["bytes"] else None)
    out("")
    days = result.get("min_age_days", KEEP_MIN_AGE_DAYS)
    t.section("Projects", out, colour, "biggest first; BEYOND 3: what gc --keep-per-project 3 would free "
                                       f"(starts unused for {days} days or more)")
    rows = [[printable(row["project"] or "(no project)"), str(row["starts"]), big(row["bytes"]),
             big(row["classes"].get("precious", 0)), big(row["classes"].get("work", 0)), big(row["regenerable"]),
             big((row.get("overflow") or {}).get("3", 0))] for row in result["projects"]]
    t.grid(["PROJECT", "STARTS", "SIZE", "PRECIOUS", "WORK", "REGENERABLE", "BEYOND 3"], rows, right={1, 2, 3, 4, 5, 6},
           out=out, colour=colour, empty="no kept start")
    out("")
    t.section("Starts", out, colour, "REGENERABLE: caches, models, toolchains and build output")
    rows = []
    for item in result["starts"][:30]:
        rows.append([printable(item["name"]), item.get("state") or "?", big(item["bytes"]),
                     big(item["classes"].get("precious", 0)), big(item["classes"].get("work", 0)),
                     big(item.get("regenerable", 0)), big(item.get("packed_bytes", 0)),
                     t.ago(item.get("last_used")),
                     printable(item["busy"]) if item["busy"] else ", ".join(
                         f"{printable(entry['path'])} {size(entry['bytes'])}" for entry in item["items"][:1]) or "-"])
    rest = result["starts"][30:]
    t.grid(["NAME", "STATE", "SIZE", "PRECIOUS", "WORK", "REGENERABLE", "PACKED", "LAST USED", "BIGGEST"], rows,
           right={2, 3, 4, 5, 6}, out=out, colour=colour, empty="no kept start",
           footer=[f"and {len(rest)} more", "", size(sum(i["bytes"] for i in rest)), "", "", "", "", "",
                   "all of them: --json"] if rest else None)
    if result["recommend"]:
        out("")
        t.section("What could be freed", out, colour, "each command shows what it removes first")
        t.grid(["SIZE", "WHAT", "COMMAND"], [[big(item["bytes"]), printable(item["what"]), item["command"]]
                                              for item in result["recommend"]], right={0}, out=out, colour=colour)


def rootfs_usage():
    """What gc would free of the MCP root file systems no server uses: {"count", "bytes"} (0 when that cannot be told)."""
    referenced = rootfs_in_use()
    found = module("statedirs").unused_rootfs(referenced) if referenced is not None else []
    return {"count": len(found), "bytes": sum(item["bytes"] for item in found)}


def narrow_grid(t, headers, rows, right, footer, optional, **kw):
    """textout.grid of HEADERS and ROWS (RIGHT: its right-aligned columns, FOOTER: its last row) with the columns of
    OPTIONAL left out, the first first, while the terminal is too narrow for all (textout.fit_columns): gc --usage's
    tables of starts and logs ran past 80 columns (cli review R5)."""
    kept, cells = t.fit_columns(headers, rows + ([footer] if footer else []), optional, indent=2)
    keep = [headers.index(name) for name in kept]
    t.grid(kept, cells[:len(rows)], right={keep.index(i) for i in right if i in keep},
           footer=cells[-1] if footer else None, **kw)


def show_usage(result, out=print, as_json=False, colour=None):
    """sandbox-ai gc --usage as text: the summary (one row per part: size, share, what gc frees of it and how), then
    a table per part (the starts with their HOME, the log folders, MCP servers, the other folders, Podman) and what
    gc would free, each command with its size and the total. COLOUR: None - on a terminal (textout.colour_enabled)."""
    if as_json:
        out(json.dumps(result, indent=2))
        return
    statedirs, t = module("statedirs"), module("textout")
    colour = t.colour_enabled() if colour is None else colour
    size, printable = statedirs.human, launcher_printable
    parts, scan = result["parts"], result["scan"]
    summary = result.get("summary") or usage_summary(result)

    def paint(text, kind):
        return t.style(text, kind, colour)

    def big(value, text=None):  # a size of 1 GiB or more stands out
        text = size(value) if text is None else text
        return paint(text, "bold") if (value or 0) >= 1 << 30 else text

    def free(value):
        return paint(size(value), "ok") if value else paint("-", "muted")
    podman_bytes = summary["total"] - result["total"]
    out(paint("What sandbox-ai keeps here: ", "bold") + big(summary["total"])
        + (f" ({size(result['total'])} in its folders, {size(podman_bytes)} in Podman)" if podman_bytes else "")
        + paint(f"  measured in {scan['seconds']:g} s", "muted"))
    if scan["partial"]:
        out(paint("  partial: the measurement ran out of time; the sizes are at least these", "warn"))
    if scan["unreadable"]:
        out(paint(f"  {scan['unreadable']} folder(s) could not be read (not counted)", "warn"))
    out("")
    t.section("Summary", out, colour, "biggest first; RECLAIMABLE: what sandbox-ai gc --caches --images frees")
    rows = [[row["title"], big(row["bytes"]), f"{row['share']:.1f}%", free(row["reclaimable"]), row["how"]]
            for row in summary["rows"]]
    t.grid(["CATEGORY", "SIZE", "SHARE", "RECLAIMABLE", "HOW"], rows, right={1, 2, 3}, out=out, colour=colour,
           footer=["Total", size(summary["total"]), "100%", size(summary["reclaimable"]), ""] if rows else None,
           empty="nothing kept here yet")

    starts = parts["starts"]
    out("")
    t.section(f"Starts: {size(starts['bytes'])} in {starts['count']} start(s)", out, colour,
              printable(t.home_short(starts["path"])))
    rows = []
    for item in starts["items"][:statedirs.TOP]:
        state = item.get("state") or "?"
        state_text = state + (", kept" if item.get("keep") else ", not kept" if item.get("keep") is False else "") \
            + (", packed" if item.get("packed") else "")
        # (the one colour per state word of every command: textout.STATES - list's own mapping is gone)
        state_text = paint(state_text, t.STATE_KIND.get(state, "muted")) if state != "stopped" else state_text
        caches = sum((item["home"].get("caches") or {}).values())
        why, goes = item.get("expires_why"), item.get("expires")
        if why == "leftover":
            expires = paint("next gc", "warn")
        elif goes:
            soon = (seconds(goes) or 0) - time.time() < EXPIRY_GRACE * 86400
            expires = paint(shown_time(goes)[:10], "warn") if soon else shown_time(goes)[:10]
        else:
            expires = "never" if why == "never" else "-"
        biggest = ", ".join(f"{printable(entry['path'])} {size(entry['bytes'])}"
                            for entry in item["home"]["biggest"][:3])
        rows.append([printable(item["name"]), state_text, big(item["bytes"]), size(caches) if caches else "-",
                     t.ago(item.get("last_used")), expires, biggest or "-"])
    rest = starts["items"][statedirs.TOP:]
    narrow_grid(t, ["NAME", "STATE", "SIZE", "CACHES", "LAST USED", "EXPIRES", "BIGGEST IN HOME"], rows, {2, 3},
                [f"and {len(rest)} more", "", size(sum(i["bytes"] for i in rest)), "", "", "", "all of them: --json"]
                if rest else None, [3, 5, 4], out=out, colour=colour, empty="no start kept")  # (its size under SIZE)
    if rows:
        out(paint("  what in the HOMEs is big, by kind: sandbox-ai gc --usage --detail [NAME]", "muted"))

    logs = parts["logs"]
    out("")
    t.section(f"Logs: {size(logs['bytes'])} in {logs['count']} log folder(s)", out, colour,
              printable(t.home_short(logs["path"])))
    if logs["kinds"]:
        out("  by kind: " + ", ".join(f"{printable(kind)} {size(value)}"
                                      for kind, value in list(logs["kinds"].items())[:8]))
    rows = [[printable(item["name"]), big(item["bytes"]), str(item["runs"]), t.ago(item.get("last_written")),
             size(item["compressible"]) if item["compressible"] else "-",
             ", ".join(f"{printable(kind)} {size(value['bytes'])}" for kind, value in list(item["kinds"].items())[:3])]
            for item in logs["items"][:statedirs.TOP]]
    rest = logs["items"][statedirs.TOP:]
    narrow_grid(t, ["FOLDER", "SIZE", "RUNS", "LAST WRITTEN", "COMPRESSIBLE", "BIGGEST KINDS"], rows, {1, 2, 4},
                [f"and {len(rest)} more", size(sum(i["bytes"] for i in rest)), "", "", "", ""] if rest else None,
                [4, 2, 3], out=out, colour=colour, empty="no logs")

    mcp_part = parts.get("mcp") or {}
    if mcp_part.get("count"):
        out("")
        t.section(f"MCP servers: {size(mcp_part['bytes'])} in {mcp_part['count']} server(s)", out, colour,
                  printable(t.home_short(mcp_part["path"])))
        t.grid(["SERVER", "SIZE"], [[printable(i["name"]), big(i["bytes"])] for i in mcp_part["items"]], right={1},
               out=out, colour=colour)

    out("")
    t.section("Other folders", out, colour)
    others = sorted((parts[key] | {"key": key} for key in ("data", "cache", "config", "runtime", "state_other",
                                                           "launcher_log", "history", "checkpoints")
                     if (parts.get(key) or {}).get("bytes")),
                    key=lambda part: -part["bytes"])
    rows = [[USAGE_TITLES[part["key"]], big(part["bytes"]),
             ", ".join(f"{printable(i['name'])} {size(i['bytes'])}" for i in (part.get("items") or [])[:4]) or "-"]
            for part in others]
    t.grid(["PART", "SIZE", "BIGGEST"], rows, right={1}, out=out, colour=colour)

    podman = result.get("podman")
    out("")
    if podman:
        t.section("Podman", out, colour, "podman system df: every software's, not only sandbox-ai's")
        rows = [[kind, str(value.get("total") if value.get("total") is not None else "-"),
                 str(value.get("active") if value.get("active") is not None else "-"), big(value["bytes"]),
                 size(value["reclaimable"]) if value.get("reclaimable") is not None else "-"]
                for kind, value in podman.items()
                if kind in ("images", "containers", "volumes") and isinstance(value, dict)
                and value.get("bytes") is not None]
        t.grid(["KIND", "COUNT", "IN USE", "SIZE", "RECLAIMABLE"], rows, right={1, 2, 3, 4}, out=out, colour=colour,
               empty="no sizes said")
        groups = podman.get("groups")
        if groups and groups.get("count"):
            out("")
            t.section("Podman images by what they are to sandbox-ai", out, colour,
                      "SIZE: what removing them frees" if groups.get("unique_sizes") else
                      "SIZE: their sizes, layers they share counted in each")
            titles = statedirs.IMAGE_GROUPS
            rows = [[titles[key][0], str(value["count"]), big(value["bytes"]),
                     paint(titles[key][1], "ok") if key in statedirs.IMAGE_LEVELS["prune"] else titles[key][1]]
                    for key, value in sorted(groups["groups"].items(), key=lambda kv: -kv[1]["bytes"])
                    if value["count"]]
            t.grid(["GROUP", "COUNT", "SIZE", "HOW"], rows, right={1, 2}, out=out, colour=colour,
                   footer=["Total", str(groups["count"]), size(groups["bytes"]), ""])
    else:
        t.section("Podman", out, colour, "not asked (no podman, or it did not answer)")

    would = result["would_free"]
    out("")
    t.section("What gc would free", out, colour, "nothing goes before you run the command")
    rows = []
    if would["leftovers"]["count"]:
        rows.append((would["leftovers"]["bytes"], "sandbox-ai gc",
                     f"the leftovers of {would['leftovers']['count']} ended start(s)"))
    if would["compress"]["bytes"]:
        ratios = ", ".join(f"{printable(kind)} {entry['ratio']:.1f}x" for kind, entry in sorted(
            (would["compress"].get("kinds") or {}).items(), key=lambda item: -item[1]["bytes"])[:4])
        rows.append((would["compress"].get("saves", would["compress"]["bytes"]), "sandbox-ai gc",
                     f"about this much by compressing {size(would['compress']['bytes'])} of logs (ended runs' logs and "
                     "older parts; how much each kind shrinks, measured on a sample" + (f": {ratios}" if ratios else "")
                     + ")"))
    expiry = would.get("expiry") or {}
    due = expiry.get("due") or {}
    if expiry.get("origin") == "default" and expiry.get("count"):
        rows.append((due.get("bytes", 0), "sandbox-ai gc",
                     f"{expiry['count']} stopped kept start(s) unused for more than {DEFAULT_KEEP_DAYS} days, with "
                     "their HOME (the default expiry"
                     + (f"; from {shown_time(expiry['removed_from'])} UTC on" if expiry.get("removed_from") else "")
                     + (f": {', '.join(map(printable, expiry['names'][:5]))}" if expiry["names"] else "")
                     + f"; switch it off: {EXPIRY_OFF})"))
    elif expiry.get("origin") == "keep_days" and expiry.get("count"):
        rows.append((expiry["bytes"], "sandbox-ai gc", f"{expiry['count']} stopped kept start(s) unused for more than "
                     f"{expiry['days']} days (keep_days), with their HOME; every start does it too"))
    aged = would.get("log_days") or {}
    if aged.get("found"):
        waits = aged.get("removed_from") and (seconds(aged["removed_from"]) or 0) > time.time()
        rows.append((aged["bytes"], "sandbox-ai gc",
                     f"{aged['found']} log file(s) older than {aged['days']} days ("
                     + ("log_days" if aged["origin"] == "log_days" else
                        "the default age limit" + (f"; from {shown_time(aged['removed_from'])} UTC on" if waits else "")
                        + f"; switch it off: {LOG_DAYS_OFF}") + "); the daily pass does it too"))
    if (would.get("rootfs") or {}).get("count"):
        rows.append((would["rootfs"]["bytes"], "sandbox-ai gc",
                     f"{would['rootfs']['count']} MCP root file system(s) no server uses"))
    if would["caches"]["bytes"]:
        rows.append((would["caches"]["bytes"], "sandbox-ai gc --caches",
                     f"the download caches (pip, uv, npm ...) in {would['caches']['count']} stopped kept HOME(s); the "
                     "tools fill them again"))
    if would["images"]["count"]:
        rows.append((would["images"]["bytes"], "sandbox-ai gc --images",
                     f"{would['images']['count']} image(s) of sandbox-ai's that a rebuild left without a name"))
    rows.sort(key=lambda row: -row[0])
    choices = [(entry["bytes"], f"sandbox-ai gc --older-than {entry['days']}",
                f"or: {entry['count']} stopped kept start(s) unused for that long, with their HOME"
                + (" (the days asked for, or keep_days)" if entry.get("chosen") else ""))
               for entry in would["older_than"] if entry["count"]]
    levels = would.get("images_levels") or {}
    for level, what in (("old", "also sandbox-ai's images no kept start uses (built again when needed)"),
                        ("prune", "also every software's images without a name (as podman image prune)")):
        entry = levels.get(level) or {}
        if entry.get("count") and entry["count"] > (levels.get("unnamed") or {}).get("count", 0):
            choices.append((entry["bytes"], f"sandbox-ai gc --images={level}",
                            f"or: {entry['count']} image(s): {what}; listed and asked first"))
    pack = would.get("pack") or {}
    if pack.get("count"):
        choices.append((pack["bytes"], f"sandbox-ai gc --pack --older-than {pack['days']}",
                        f"or: pack {pack['count']} stopped kept HOME(s) unused for that long into an archive each - "
                        "most of this is freed, they are unpacked when resumed"))
    choices += [(entry["bytes"], f"sandbox-ai gc --logs-older-than {entry['days']}",
                 f"or: {entry['count']} log folder(s) nothing was written into for that long"
                 + (f": {', '.join(map(printable, entry['folders'][:3]))}" + (" ..." if entry["count"] > 3 else "")))
                for entry in would.get("logs_older_than") or [] if entry["count"]]
    total = would.get("total") or {"bytes": sum(row[0] for row in rows), "command": "sandbox-ai gc --caches --images"}
    t.grid(["SIZE", "COMMAND", "WHAT"], [[free(value), command, what] for value, command, what in rows + choices],
           right={0}, out=out, colour=colour, empty="nothing: all is in use or kept",
           footer=[size(total["bytes"]), total["command"], "Total: all of the above but the \"or:\" choices"]
           if rows else None)
    if expiry.get("origin") == "off":
        out(paint("  kept starts never expire (keep_days 0 in your defaults)", "muted"))
    if aged.get("origin") in ("default", "log_days"):
        out(paint(f"  logs older than {aged['days']} days are removed by gc and its daily pass ("
                  + ("log_days in your defaults" if aged["origin"] == "log_days" else
                     f"the default; never: {LOG_DAYS_OFF}") + ")", "muted"))
    elif aged.get("origin") == "off":
        out(paint("  logs are kept until their size limits (log_days 0 in your defaults)", "muted"))


def shown_time(value):
    """An ISO time of a record (UTC) as "YYYY-MM-DD HH:MM", or "-"."""
    if not isinstance(value, str) or len(value) < 16:
        return "-"
    return value[:16].replace("T", " ")


HEADERS = ["NAME", "KIND", "AGENT", "STATE", "MODE", "VERSION", "STARTED", "HOME", "WORKSPACE"]
EMPTY = "Nothing runs, no start is kept. Start one: sandbox-ai claude (or another agent)"
EMPTY_FILTERED = "Nothing runs. Start one: sandbox-ai claude (or another agent)"
# Left out where the terminal is too narrow for every column (textout.fit_columns), the first first: HOME, KIND (the
# name's colour says it), STARTED, VERSION (the line below the table names an older one), MODE. --json has them all.
NARROW_DROPS = (7, 1, 6, 5, 4)
# The MODE column: the security mode, "pentest" for a start in Pentest Mode (sandbox-ai pentest), ", ask allow" after
# it for a start with --ask allow (never a question, every one allowed; the app and the web warn alike) - the detail
# is in list --json ("mode", "pentest", "ask"). A state word's colour is textout.STATES' (one colour per word for
# every command); a state not there: muted.
ASK_ALLOW_STATE = "ask allow"
PENTEST_STATE = "pentest"
# What a state's terminal adds, short (the line below the table says which log, and what to do).
TERMINAL_STATES = {"starting": " (starting)", "missing": " (no terminal)", "ended": " (no agent)"}
KIND_STYLES = {"session": "accent", "run": "blue", "mcp": "magenta"}
HELPER_PREFIX = "mcp-helper-"  # an MCP server that is another agent, a lead's helper (agent_sandbox.HELPER_PREFIX)
TREE = ("├─ ", "└─ ")
TREE_ASCII = ("|- ", "`- ")


def colour_choice(when, stream=None):
    """Whether list colours its table: WHEN is "always", "never" (--no-color) or "auto"/None: only on a terminal, and
    not with NO_COLOR set or TERM=dumb (FORCE_COLOR forces it; textout.colour_enabled)."""
    if when in ("always", "never"):
        return when == "always"
    return module("textout").colour_enabled(stream or sys.stdout)


def tree_marks(stream=None):
    """The tree markers of the grouped listing: box drawing where the output can carry it, else ASCII."""
    encoding = str(getattr(stream or sys.stdout, "encoding", "") or "").lower().replace("-", "")
    return TREE if encoding in ("utf8", "utf_8") else TREE_ASCII


def kind_style(entry):
    """The colour of a row's NAME and KIND: sessions cyan, runs blue, MCP servers magenta, helpers violet."""
    if entry.get("kind") == "mcp" and str(entry.get("name", "")).startswith(HELPER_PREFIX):
        return "violet"
    return KIND_STYLES.get(entry.get("kind"), "muted")


def row(entry, colour, mark="", under=None):
    """One row of the table for ENTRY: MARK before its name (the tree marker of a row below another), UNDER the name
    of the start it is shown below (its other users are named instead of all of them)."""
    t = module("textout")
    printable = module("sessions").printable  # the launcher's (a listing loads no launcher)
    serves = entry.get("serves") or []
    if under is None:
        where = entry.get("workspace") or ("serves " + ", ".join(serves) if serves else
                                           "leftover: no start uses it" if entry.get("leftover") else "-")
    else:
        others = [name for name in serves if name != under]
        also = "also serves " + ", ".join(others) if others else ""
        where = entry.get("workspace") or also or "-"
        where = f"{where}  ({also})" if entry.get("workspace") and also else where
    if services_text(entry):
        where = f"{where}  [{services_text(entry)}]"
    return [t.style(mark, "muted", colour) + t.style(printable(entry["name"]), kind_style(entry), colour),
            t.style(entry["kind"], kind_style(entry), colour),
            printable(entry.get("agent") or "-"),
            t.style(entry["state"] + ("" if entry.get("paused_by") != "canary" else " by a canary" if entry["state"] == "paused"
                                    else "; a canary had paused it")
                    + (", expired" if entry.get("expired") else "")
                    + TERMINAL_STATES.get(entry.get("terminal"), ""),
                    t.STATE_KIND.get(str(entry["state"]), "muted") if entry.get("terminal") not in ("missing", "ended")
                    and not entry.get("paused_by") else "bad", colour)
            + (t.style(", at limit", "bad" if any(item.get("level") == "critical" for item in entry["load"])
                       else "warn", colour) if entry.get("load") else ""),
            mode_cell(entry, colour),
            version_cell(entry, colour),
            module("textout").ago(entry.get("started")),
            entry.get("home") or "-",
            printable(module("textout").home_short(where))]


def older_version(entry, installed=None):
    """Whether ENTRY runs (or is paused) on an older sandbox-ai than the installed one: it keeps that one's proxy and
    runtime until it is restarted."""
    installed = installed_version() if installed is None else installed
    started_by = entry.get("version")
    return entry.get("state") in ("running", "paused") and bool(version_tuple(started_by)) and \
        bool(version_tuple(installed)) and version_tuple(started_by) < version_tuple(installed)


def mode_cell(entry, colour):
    """The MODE cell of ENTRY: its security mode ("pentest" in Pentest Mode, in red), ", ask allow" after it when every
    question is allowed unasked (red); "-" when none is recorded."""
    t, printable = module("textout"), module("sessions").printable
    pentest = entry.get("pentest") is True
    shown = t.style(PENTEST_STATE, "bad", colour) if pentest else \
        printable(str(entry["mode"]))[:20] if entry.get("mode") else ""
    if entry.get("ask") == "allow":
        shown += (", " if shown else "") + t.style(ASK_ALLOW_STATE, "bad", colour)
    return shown or "-"


def version_cell(entry, colour):
    """The VERSION cell of ENTRY: the sandbox-ai that started it, an older one than the installed in the warning
    colour; "-" when it is not recorded."""
    printable = module("sessions").printable
    shown = printable(str(entry.get("version")))[:20] if entry.get("version") else "-"
    return module("textout").style(shown, "warn", colour) if older_version(entry) else shown


def grouped(found, colour, marks=TREE):
    """The rows of the grouped listing: each start (in the listed order) with what belongs to it below it (parents():
    the MCP servers and helpers it started or uses, a helper's own below its lead), then the MCP servers no listed
    start uses. A server several starts use is shown once, below the one it was started for (else the first), and
    names the others ("also serves ...")."""
    below = parents(found)
    children = {}
    for index in range(len(found)):
        if index in below:
            children.setdefault(below[index], []).append(index)
    tops = sorted((index for index in range(len(found)) if index not in below), key=lambda i: newest_first(found[i]))
    tops = [i for i in tops if found[i].get("kind") != "mcp"] + [i for i in tops if found[i].get("kind") == "mcp"]
    rows = []
    for index in tops:
        rows.append(row(found[index], colour))
        mine = children.get(index, [])
        for position, child in enumerate(mine):
            rows.append(row(found[child], colour, marks[position == len(mine) - 1], found[index]["name"]))
    return rows


def newest_first(entry):
    """The order of the table's rows: running first, then paused, stopped ...; the newest start first in each."""
    return (STATE_ORDER.get(entry.get("state"), 9), -(module("textout").utc_seconds(entry.get("started")) or 0),
            str(entry.get("name")))


LIVE_STATES = ("running", "paused", "orphaned", "damaged")  # shown by default (damaged: it needs a look)


def is_helper(entry):
    return entry.get("kind") == "mcp" and str(entry.get("name", "")).startswith(HELPER_PREFIX)


def shown_filter(found, stopped=False, mcp=False):
    """(what `list` shows, what it leaves out) of FOUND: by default what runs (as `docker ps`) - the starts that run,
    are paused, orphaned or damaged, with their helpers; STOPPED adds the stopped and ended starts, MCP the MCP
    server sandboxes (a helper is its lead's, shown with it)."""
    shown_, hidden = [], []
    for entry in found:
        if entry.get("kind") == "mcp" and not is_helper(entry):
            keep = mcp
        else:
            keep = stopped or entry.get("state") in LIVE_STATES
        (shown_ if keep else hidden).append(entry)
    return shown_, hidden


def hidden_text(hidden):
    """One line: what is not shown and the option that shows it; None when nothing is left out."""
    starts = sum(1 for entry in hidden if entry.get("kind") != "mcp" or is_helper(entry))
    servers = len(hidden) - starts
    parts = ([f"{starts} stopped start{'s' if starts != 1 else ''} (--stopped)"] if starts else []) + \
        ([f"{servers} MCP server{'s' if servers != 1 else ''} (--mcp)"] if servers else [])
    return f"Not shown: {', '.join(parts)}; everything: --all" if parts else None


def show(found, out=print, as_json=False, colour=None, flat=False, marks=None, trunc=True, hidden=None):
    """The table of FOUND (entries()), or JSON (AS_JSON: never coloured, in the order of FOUND). COLOUR: True, False,
    or None for colour_choice("auto"). FLAT: one row per entry; else grouped() (MARKS: the tree markers, default
    tree_marks()). Running first, the newest first (newest_first). TRUNC: the workspace cut to the terminal's width
    (its end kept, "…/app"); False (--no-trunc): whole, wrapped."""
    if as_json:
        out(json.dumps(found, indent=2))
        return
    colour = colour_choice("auto") if colour is None else colour
    rows = [row(entry, colour) for entry in sorted(found, key=newest_first)] if flat else \
        grouped(found, colour, marks or tree_marks())
    # The workspace last: it is the longest (cut to the terminal's width, or wrapped there with --no-trunc).
    t = module("textout")
    if rows:
        headers, rows = t.fit_columns(HEADERS, rows, NARROW_DROPS)
        t.table(headers, rows, out, indent=0, colour=colour, truncate="middle" if trunc else None)
    elif len(EMPTY_FILTERED if hidden else EMPTY) <= t.width():
        out(t.style(EMPTY_FILTERED if hidden else EMPTY, "muted", colour))
    else:
        t.prose(EMPTY_FILTERED if hidden else EMPTY, out, "muted", colour=colour)
    # An orphaned start: why (its supervisor's end, as recorded) and what to do, below the table.
    t, printable = module("textout"), module("sessions").printable
    for entry in found:
        if entry.get("state") == "orphaned" and entry.get("orphaned_why"):
            warned((f"{printable(entry['name'])} is orphaned: ", printable(entry["orphaned_why"])), out, colour, "bad")
        elif entry.get("kind") == "mcp" and entry.get("leftover"):
            shown = printable(str(entry["name"])[len("mcp-"):])
            warned((f"{printable(entry['name'])} is a leftover: ", printable(entry["leftover"])
                    + f"; end it with: sandbox-ai mcp stop {shown} (sandbox-ai gc --dry-run lists them all)"), out,
                   colour, "bad")
        elif entry.get("state") == "running" and entry.get("terminal") in ("missing", "ended"):
            # "(no terminal: see its log)" in its row: which log, and what to do
            shown = printable(entry["name"])
            log = f"{printable(str(entry['directory']))}/supervisor.log" if entry.get("directory") else "its log"
            what = "without a terminal to attach to" if entry["terminal"] == "missing" else \
                "without an agent (its tmux session ended)"
            warned((f"{shown} runs {what}", f"; its log: {log}; end it with: sandbox-ai stop {shown}, then start it "
                    f"again: sandbox-ai resume {shown}"), out, colour, "bad")
    for line in load_lines(found):  # (working at a limit for most of the last minutes: the command that raises it)
        warned(line[:2], out, colour, "bad" if line[2] else "warn")
    installed = installed_version()
    older = [entry for entry in found if older_version(entry, installed)]
    for line in restart_lines(older, "an older sandbox-ai", installed):
        warned(line, out, colour)
    # (image_refresh.marked: the image its name has now was built since it started)
    newer_image = [entry for entry in found
                   if entry.get("older_image") is True and entry.get("state") in ("running", "paused")]
    for line in restart_lines(newer_image, "an older image", named=True):
        warned(line, out, colour)
    said = hidden_text(hidden or [])
    if said:
        t.prose(said, out, "muted", colour=colour)


def load_lines(found, most=3):
    """(warning, the rest, critical) per start of FOUND that works at a limit (its "load"): the one that is highest
    of it, with the command that raises that limit - MOST starts named, the others counted."""
    printable = module("sessions").printable
    loaded = [entry for entry in found if entry.get("load") and entry.get("state") in ("running", "paused")]
    lines = []
    for entry in loaded[:most]:
        load = sorted(entry["load"], key=lambda item: (item.get("level") != "critical", -(item.get("percent") or 0)))
        top, name = load[0], printable(entry["name"])
        words = {"memory": "memory", "swap": "swap", "cpu": "CPU"}
        more = [f"{words.get(item.get('resource'), '?')} {item.get('percent') or 0:.0f} %" for item in load[1:]]
        argv = top.get("argv") if isinstance(top.get("argv"), list) and (len(top["argv"]) == 4 or len(
            top["argv"]) == 5 and top["argv"][4] == "--keep") else None  # (--keep: a kept start's, 0.2.92)
        rest = (f"; raise it: sandbox-ai limits {name} {printable(argv[2])} {printable(argv[3])}"
                + (" --keep" if len(argv) == 5 else "") if argv else
                "; run fewer things at once in it") + (f" (also {', '.join(more)})" if more else "")
        lines.append((f"{name} works at {top.get('percent') or 0:.0f} % of its "
                      f"{words.get(top.get('resource'), '?')} limit", rest, top.get("level") == "critical"))
    if len(loaded) > most:
        lines.append((f"{len(loaded) - most} more work at a limit", ": sandbox-ai list --json (\"load\")",
                      any(item.get("level") == "critical" for entry in loaded[most:] for item in entry["load"])))
    return lines


def warned(line, out, colour, kind="warn"):
    """A (warning, the rest) pair (restart_lines') wrapped at the terminal's width (its rest indented by 2), the
    warning in the colour KIND."""
    t = module("textout")
    warning, rest = line
    at = 0
    for index, part in enumerate(t.wrap(warning + rest, max(20, t.width() - 2))):
        start = (warning + rest).index(part, at)
        at = start + len(part)
        cut = max(0, min(len(part), len(warning) - start))
        out(("  " if index else "") + t.style(part[:cut], kind, colour) + part[cut:])


def restart_lines(entries, what, installed=None, named=False):
    """At most two lines (each a (warning, the rest) pair) for the ENTRIES that run on WHAT ("an older sandbox-ai",
    "an older image") - how to give them the installed one: the kept starts by a restart (resume NAME --restart), a
    run that is no kept start by ending it and starting it anew (resume --restart refuses it: it keeps nothing to
    start again with). One start is named; several are counted (the VERSION column says which) - with NAMED (no
    column says it) the first five named too."""
    printable = module("sessions").printable
    kept = [entry for entry in entries if entry.get("directory")]
    plain = [entry for entry in entries if not entry.get("directory")]
    lines = []
    for group, way in ((kept, "sandbox-ai resume {} --restart"),
                       (plain, "end it (sandbox-ai stop {}) and start it anew")):
        if not group:
            continue
        if len(group) == 1:
            shown = printable(group[0]["name"])
            which = f" ({printable(str(group[0].get('version')))}; installed: {printable(installed)})" \
                if installed and group[0].get("version") else ""
            lines.append((f"{shown} runs on {what}{which}", ": " + way.format(shown)))
        else:
            each = way.format("NAME").replace("end it", "end each")
            names = ", ".join(printable(entry["name"]) for entry in group[:5]) + \
                (f" and {len(group) - 5} more" if len(group) > 5 else "")
            lines.append(((f"{len(group)} starts run on {what}" if group is kept else
                           f"{len(group)} runs without a kept start are on {what}") + (f" ({names})" if named else ""),
                          f": {'restart each with ' if group is kept else ''}{each}"))
    return lines


def version_tuple(value):
    """A version X.Y.Z as a tuple of numbers to compare, or None for anything else."""
    match = re.fullmatch(r"([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})", str(value)) if isinstance(value, str) else None
    return tuple(int(part) for part in match.groups()) if match else None


def installed_version():
    """The sandbox-ai installed here (agent_sandbox.py's __version__, read from its first lines: no launcher loaded),
    or None."""
    try:
        with open(Path(__file__).resolve().parent / "agent_sandbox.py", encoding="utf-8") as handle:
            head = handle.read(65536)
    except OSError:
        return None
    match = re.search(r'^__version__ = "([^"]+)"', head, re.M)
    return match.group(1) if match else None


def event_details(entry):
    """What a history entry says besides its event and run, as one line."""
    printable = launcher_printable
    event = entry.get("event")
    if event == "exit":
        return f"status {entry['status']}" if isinstance(entry.get("status"), int) else "status unknown"
    if event == "rename":
        if entry.get("to"):
            return f"renamed to {printable(str(entry['to']))}"
        return f"renamed from {printable(str(entry.get('from')))}"
    if event in ("start", "rebirth"):
        again = entry.get("released_again")
        words = [str(w) for w in again if isinstance(w, str)] if isinstance(again, list) else []
        return " ".join(printable(str(entry[key])) for key in ("agent", "workspace") if entry.get(key)) + (
            f"; released again for this run: {printable(' '.join(words))[:600]}" if words else "")
    if event == "mode":  # sandbox-ai mode: the security mode changed while it ran, or with a restart
        return (f"security mode {printable(str(entry.get('was')))} -> {printable(str(entry.get('to')))}"
                + (f" ({printable(str(entry['how']))})" if entry.get("how") else ""))
    if event == "restore-home" and isinstance(entry.get("paths"), list):
        return "put back: " + ", ".join(printable(str(path)) for path in entry["paths"])
    return printable(str(entry.get("note") or ""))


def show_history(name, out=print, as_json=False, colour=None):
    """The history of NAME (a name, or a start's id or run id: then the history of its current name)."""
    found = history(name) if valid_name(name) else []
    if not found:
        try:
            entry = find(name)
        except ValueError:
            entry = None
        if entry is not None and entry["name"] != name:
            name, found = entry["name"], history(entry["name"])
    if as_json:
        out(json.dumps(found, indent=2))
        return 0
    t = module("textout")
    printable = launcher_printable
    t.table(["TIME (UTC)", "EVENT", "RUN", "DETAILS"],
            [[shown_time(e.get("time")), printable(str(e.get("event"))), printable(str(e.get("run") or "-")),
              event_details(e)] for e in found], out, indent=0, colour=colour,
            empty=f"no history of {printable(str(name))}")
    return 0


# -- list --json --watch: a long poll for the starts --
#
# The app asked every host `list --json` every 10 s over SSH (a Python start there each time). `list --json --watch`
# instead waits ON the host: it looks at the mtimes of the sessions' and the runs' files (a few stat calls, four times a
# second) and lists again only when one changed - or every LIST_WATCH_FULL seconds whatever they say (a launcher that
# died, a terminal that ended, a clock) - and answers when the listing differs from what the caller's STAMP describes,
# or after at most the timeout. The listing is the one `list --json` prints (the same code).
LIST_WATCH_TICK = 0.25  # seconds between two looks at the files' stamps
LIST_WATCH_FULL = 5.0  # seconds after which the listing is made again whatever the files say
LIST_WATCH_QUIET_NS = 50_000_000  # a file changed less than this long before a look may change again within the tick


def list_watch_signal(now_ns=None):
    """What the files the listing reads look like now (their dev, inode, size and mtime), or None while one changed
    less than LIST_WATCH_QUIET_NS ago (look again): the sessions folder and each session's session.json and exit.json,
    each runs folder and each run's folder and run.json."""
    now_ns = time.time_ns() if now_ns is None else now_ns
    seen = []

    def look(path):
        try:
            info = os.stat(path)
        except OSError:
            seen.append((str(path), None))
            return True
        seen.append((str(path), info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
        return now_ns - info.st_mtime_ns >= LIST_WATCH_QUIET_NS

    quiet = True
    groups = []
    with contextlib.suppress(Exception):
        groups.append((module("sessions").root(), ("session.json", "exit.json")))
    with contextlib.suppress(Exception):
        groups += [(directory, ("run.json",)) for directory in module("net").run_dirs()]
    for folder, names in groups:
        quiet = look(folder) and quiet
        try:
            children = sorted(os.listdir(folder))
        except OSError:
            continue
        for child in children:
            quiet = look(Path(folder) / child) and quiet
            for name in names:
                quiet = look(Path(folder) / child / name) and quiet
    return tuple(seen) if quiet else None


def list_stamp(found):
    """A short word for FOUND (entries): the same starts in the same states give the same stamp."""
    import hashlib
    return hashlib.sha1(json.dumps(found, sort_keys=True, default=str).encode()).hexdigest()[:16]


def watched_entries(since=None, timeout=None, include_all=False, listing=None, sleep=time.sleep, clock=time.monotonic):
    """(found, stamp): the listing `list --json` prints (LISTING(), default: entries with the storage sizes) as soon as
    it differs from what SINCE (a stamp this returned before) describes - at once without a SINCE or with an old one -
    else after TIMEOUT seconds (approvals.watch_timeout: at most 25) with the same stamp."""
    approvals = module("approvals")
    deadline = clock() + approvals.watch_timeout(approvals.WATCH_MAX if timeout is None else timeout)
    listing = listing or (lambda: with_marks(entries(include_all)))
    seen = list_watch_signal()
    found = listing()
    stamp = list_stamp(found)
    if since != stamp:
        return found, stamp
    listed_at = clock()
    while True:
        left = deadline - clock()
        if left <= 0:
            return listing(), stamp
        sleep(min(LIST_WATCH_TICK, left))
        now = clock()
        look = list_watch_signal()
        if look is not None and look == seen and now - listed_at < LIST_WATCH_FULL:
            continue
        seen, listed_at = look, now
        found = listing()
        new = list_stamp(found)
        if new != stamp:
            return found, new


LIST_COMMANDS = ("list", "ps")  # ps: another name for list, with its own parser (its usage and help name it)
LIST_HELP = """What runs, as docker ps shows it: the starts that run, are paused or orphaned, with their helpers.
--stopped adds the stopped starts (their HOME kept, to resume), --mcp the running MCP server sandboxes, --all
everything (also the MCP servers that do not run). A line below the table says what is not shown, another names a
running start an older sandbox-ai started (it keeps that one's proxy and runtime until resume NAME --restart).
--json lists everything, as before.

Grouped by default: each start with the MCP servers and helpers that belong to it below it (├─, └─): the servers
it was started with or uses, a helper below its lead. A server several starts use is shown once, below the start it
was started for (else the first that uses it), and names the others ("also serves ..."). The MCP servers no listed
start uses follow the starts. --flat lists every row on its own. Running starts first, the newest first;
STARTED says how long ago ("2 hours ago"), WORKSPACE writes your HOME as ~ and is cut to the terminal's width
from the left ("…/src/app"; whole with --no-trunc). --json is unchanged: every field, full values, UTC times.

Colour on a terminal (not with NO_COLOR set or TERM=dumb; --color=always forces it, --no-color turns it off):
KIND and NAME by kind (session cyan, run blue, MCP server magenta, helper violet), STATE by state (running green,
paused yellow, damaged red, stopped grey). A start with --ask allow says after its state, in red, that it asks
nothing and allows every question ("ask" in --json: on, off or allow).

Every user's starts (root only): --all-users lists them with a USER column first ("user", "uid" in --json), the
same filters; --user USER one user's. Each user's state is read as data (never through a link they planted), their
Podman asked as them; a user not logged in (no /run/user/UID) shows "unknown (not logged in)". On one of them, as
that user with root's own copy: sandbox-ai stop|logs|report USER:NAME, list --history USER:NAME."""


def parser():
    p = argparse.ArgumentParser(prog="sandbox-ai", description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False,
                                epilog="\n\n".join(__doc__.split("\n\n")[1:4]))
    commands = p.add_subparsers(dest="command", required=True)
    for command in LIST_COMMANDS:
        listing = commands.add_parser(command, help="what runs and what is kept" if command == "list"
                                      else "the same as list", description=LIST_HELP,
                                      formatter_class=argparse.RawDescriptionHelpFormatter)
        listing.add_argument("-a", "--all", action="store_true",
                             help="everything: the stopped starts and every MCP server sandbox, also those that do "
                                  "not run")
        listing.add_argument("-s", "--stopped", action="store_true",
                             help="also the stopped starts (their HOME kept, to resume)")
        listing.add_argument("-m", "--mcp", action="store_true", help="also the running MCP server sandboxes")
        listing.add_argument("-H", "--history", metavar="NAME", help="what happened to NAME instead")
        listing.add_argument("--folders", action="store_true",
                             help="the host folders of the starts instead: each running start's workspaces and HOME, "
                                  "each kept start's (what the desktop app's Files page offers)")
        listing.add_argument("-j", "--json", action="store_true",
                             help="as JSON, for scripts and the desktop app (never coloured)")
        listing.add_argument("-w", "--watch", action="store_true",
                             help="with --json: wait until the starts change, then list them (a long poll): "
                                  "{\"stamp\": ..., \"entries\": [the same list]}; --since and --timeout")
        listing.add_argument("--since", metavar="STAMP",
                             help="with --watch: the stamp of the last listing: wait while it still holds (without: "
                                  "answers at once)")
        listing.add_argument("--timeout", type=float, default=None, metavar="SECONDS",
                             help="with --watch: wait at most this long (default and most: 25)")
        listing.add_argument("-f", "--flat", action="store_true",
                             help="one row per start and MCP server in start order, nothing grouped below a start")
        listing.add_argument("--color", dest="color", choices=["auto", "always", "never"], default="auto",
                             metavar="WHEN",
                             help="colour the table: auto (the default: on a terminal, not with NO_COLOR set), always or "
                                  "never")
        listing.add_argument("-nc", "--no-color", dest="color", action="store_const", const="never",
                             help="without colour (the same as --color=never)")
        listing.add_argument("--no-trunc", "--wide", dest="no_trunc", action="store_true",
                             help="nothing shortened: a long workspace wraps instead of being cut to the "
                                  "terminal's width with …")
        listing.add_argument("--all-users", action="store_true",
                             help="root only: every user's starts on this host, with a USER column (each user's "
                                  "state read as data, their Podman asked as them; the same filters)")
        listing.add_argument("--user", metavar="USER",
                             help="root only: USER's starts alone (as --all-users); with --history NAME: that "
                                  "history, read as USER (also --history USER:NAME)")
    renamed = commands.add_parser("rename", help="another name for a start (its run id stays)")
    renamed.add_argument("old", metavar="OLD")
    renamed.add_argument("new", metavar="NEW", nargs="?", help="its new name (default: a fresh codename)")
    renamed.add_argument("-c", "--codename", action="store_true",
                         help="a fresh codename such as brisk-otter-lantern (the same as giving no NEW; a NEW "
                              "given wins)")
    collect = commands.add_parser("gc", help="remove leftovers, and kept starts unused for --older-than DAYS")
    collect.add_argument("-o", "--older-than", type=int, metavar="DAYS",
                         help="also the stopped kept starts (with their HOME) unused for more than DAYS days, and old "
                              "histories (default: keep_days of defaults.json, else none)")
    collect.add_argument("-n", "--dry-run", action="store_true",
                         help="say what would go (the MCP servers no start uses any more included), remove nothing")
    collect.add_argument("-j", "--json", action="store_true", help="as JSON")
    collect.add_argument("--caches", action="store_true",
                         help="also empty the download caches (pip, uv, npm, Cargo's registry, Go's modules, Gradle, "
                              "Maven ...) in the HOMEs of the stopped kept starts; the tools fill them again when needed "
                              "(state_classes.CACHES lists them; the test tools' browsers only with --toolchains)")
    collect.add_argument("--models", action="store_true",
                         help="with --caches: also the downloaded models (Hugging Face, PyTorch hub) in the HOMEs of "
                              "the stopped kept starts - large, fetched again by their tools; shown first and asked "
                              "(or --yes)")
    collect.add_argument("--keep-per-project", type=int, metavar="N",
                         help="also remove, of each project's kept starts, those beyond the newest N that are stopped "
                              "and unused for --min-age days (default 14) - with their HOME, conversations included; "
                              "listed with dates and sizes first and asked (or --yes), never a start that runs, is "
                              "paused or orphaned, nor one on a folder of yours (--state-dir)")
    collect.add_argument("--min-age", type=int, metavar="DAYS",
                         help="with --keep-per-project: only starts unused for that many days (default 14)")
    collect.add_argument("--report", action="store_true",
                         help="remove nothing: where the space of the kept starts is - per project and per start, "
                              "by what it is: precious (conversations, memory, settings, logins), the agent's work, "
                              "caches, models, toolchains, build output, packed HOMEs - and what gc could free")
    collect.add_argument("--images", nargs="?", const="unnamed", choices=["unnamed", "old", "prune"],
                         metavar="LEVEL",
                         help="also remove Podman images, never one a container uses: unnamed (the default) "
                              "sandbox-ai's that a rebuild left without a name; old: also sandbox-ai's that no kept "
                              "start uses (other agents, variants; built again when needed); prune: also every "
                              "software's images without a name, as podman image prune. old and prune are listed "
                              "first and asked (or --yes)")
    collect.add_argument("--build-output", action="store_true",
                         help="also remove the build output and temp folders (node_modules, Rust target/, virtualenvs, "
                              "__pycache__, tmp/ ...) in the HOMEs of the stopped kept starts; shown first and asked "
                              "(or --yes)")
    collect.add_argument("--toolchains", action="store_true",
                         help="also remove the toolchains (rustup, nvm, SDKMAN, pyenv, uv's Pythons ...) in the HOMEs "
                              "of the stopped kept starts - their tools install them again; shown first and asked "
                              "(or --yes)")
    collect.add_argument("--transcripts", type=int, metavar="DAYS",
                         help="also remove the agents' transcripts (Claude, Codex) older than DAYS days in the HOMEs "
                              "of the stopped kept starts - never the newest of a conversation folder, the one resume "
                              "continues; shown first and asked (or --yes)")
    collect.add_argument("--compact-transcripts", type=int, metavar="DAYS",
                         help="also compress the agents' transcripts (Claude, Codex, Pi) older than DAYS days in place "
                              "(gzip, FILE.jsonl.gz; read as before by session files, export and resume) - never the "
                              "newest of a conversation, each read back and compared before the original goes; also "
                              "of a running start (its agent only appends to the newest); shown first and asked (or "
                              "--yes)")
    collect.add_argument("--only", action="store_true",
                         help="nothing but what --caches, --build-output, --toolchains, --transcripts, "
                              "--compact-transcripts, --images and --logs-older-than name: no leftovers, no expiry, no "
                              "log compression, no storage rules (what the storage check's plan runs)")
    collect.add_argument("--check", action="store_true",
                         help="the storage check: apply the storage rules of your defaults, measure, and list what "
                              "could be freed - each with how much, the exact command and whether it is safe while "
                              "starts run - and each start's growth since the last check (kept in the state folder); "
                              "with --home NAME: that start's storage alone (nothing applied or recorded); --dry-run: "
                              "nothing applied or recorded")
    collect.add_argument("--pack", action="store_true",
                         help="only pack the HOMEs of the stopped kept starts (with --older-than DAYS: those unused "
                              "for that long) into a compressed archive beside them, unpacked again when they are resumed; "
                              "each written, read back and compared before the HOME goes; shown first and asked (or "
                              "--yes)")
    collect.add_argument("--unpack", metavar="NAME",
                         help="only unpack the packed HOME of NAME now (resume does it by itself)")
    collect.add_argument("--home", action="append", default=[], metavar="NAME",
                         help="with --caches, --build-output, --toolchains, --transcripts, --compact-transcripts or "
                              "--pack: only this start's HOME (repeatable); with --logs-older-than: the log files of "
                              "its project instead of whole log folders; with --check: that start's storage")
    collect.add_argument("-y", "--yes", action="store_true",
                         help="with --build-output, --toolchains, --transcripts, --compact-transcripts, --caches, "
                              "--logs-older-than or --pack: without asking")
    collect.add_argument("--logs-older-than", type=int, metavar="DAYS",
                         help="also remove the log folders (logs/PROJECT-HASH) nothing was written into for more than "
                              "DAYS days - projects that are gone, or not used for that long - with their reports; "
                              "never one a registered run logs into")
    collect.add_argument("--no-compact", action="store_true",
                         help="leave the logs as they are (by default gc compresses the logs of runs that ended and "
                              "splits large shared logs)")
    collect.add_argument("--color", dest="color", choices=["auto", "always", "never"], default="auto", metavar="WHEN",
                         help="with --usage or --report: colour its tables: auto (the default: on a terminal, not with "
                              "NO_COLOR set), always or never")
    collect.add_argument("--no-color", dest="color", action="store_const", const="never",
                         help="with --usage or --report: without colour (the same as --color=never)")
    collect.add_argument("--detail", nargs="?", const="", metavar="NAME",
                         help="with --usage: what is in the kept HOMEs by kind - download caches, toolchains, agent "
                              "state (transcripts ...), build output and temp, the agent's other work; with NAME: "
                              "that start's HOME in depth")
    collect.add_argument("-u", "--usage", action="store_true",
                         help="remove nothing: how big each part of what sandbox-ai keeps here is (starts and their "
                              "HOMEs, the logs of each project, MCP servers, Podman's images ...), the biggest items, "
                              "and what gc would free")
    for command, text_ in (("attach", "this terminal into a running start (detach again: Ctrl-b d)"),
                           ("pause", "freeze every process of a start"),
                           ("resume", "thaw a paused start, or bring a stopped one back"),
                           ("stop", "end a start; what it keeps stays"),
                           ("delete", "remove a stopped start with its kept HOME")):
        sub = commands.add_parser(command, help=text_, allow_abbrev=False)
        sub.add_argument("name", metavar="NAME", **({"nargs": "?"} if command == "stop" else {}))
        if command == "stop":
            sub.add_argument("-w", "--wait", type=float, metavar="SECONDS",
                             help="how long to wait for it (each of them) to end (default 30)")
            sub.add_argument("-a", "--all", action="store_true",
                             help="every start of yours on this host that runs, is paused or orphaned (sessions, "
                                  "runs, tasks; not the MCP servers), side by side; asked first with the list")
            sub.add_argument("-y", "--yes", action="store_true", help="with --all: without asking")
            saving = sub.add_mutually_exclusive_group()
            saving.add_argument("--keep", dest="keep", action="store_true", default=None,
                                help="save what it got during its run that its project file lacks (the ticked items "
                                     "of sandbox-ai keep NAME) into its .sandbox-ai.json, without asking")
            saving.add_argument("--no-keep", dest="keep", action="store_false",
                                help="save nothing into its project file, whatever your keep_at_stop says")
            sub.add_argument("--user", metavar="USER",
                             help="root only: stop USER's start NAME (also NAME as USER:NAME), run as USER with "
                                  "root's own sandbox-ai copy (sandbox-ai list --all-users shows them)")
        if command == "delete":
            sub.add_argument("-y", "--yes", action="store_true", help="confirm the removal of its HOME")
            sub.add_argument("--damaged", action="store_true",
                             help="remove a damaged start (its session.json cannot be read) with its directory and "
                                  "the HOME in it; refused while a process still runs for it")
            sub.add_argument("--artex-data", choices=("keep", "delete"),
                             help="ARTEX's data of the start (its findings, a Podman volume): keep it or delete it "
                                  "too, without asking (default: asked on a terminal, else kept; sandbox-ai artex "
                                  "data lists those kept)")
        if command == "attach":
            sub.add_argument("--agent", metavar="AGENT",
                             help="the terminal of an agent beside its own: one --with at its start or added while it "
                                  "runs (sandbox-ai agents add START AGENT) - each its own tmux session in the sandbox")
            shells = commands.add_parser(
                "shell", allow_abbrev=False, usage="sandbox-ai shell [-h] [-n] NAME [-- COMMAND ...]",
                help="a shell of yours in a running start, under the agent's rules (or one COMMAND)",
                description="Open a shell in the running start NAME - or run COMMAND there, its exit status "
                            "passed on - under exactly the agent's rules: the same user, /work, environment, "
                            "firewall, proxy and CA, no capability, the start's mounts only, as the agent's own "
                            "tmux window \"shell\". Only a start in tmux (the ones attach reaches) has one. Recorded "
                            "in its activity timeline. Another host's: sandbox-ai hosts run HOST -- shell NAME.")
            shells.add_argument("name", metavar="NAME")
            shells.add_argument("-n", "--no-tty", action="store_true",
                                help="without a terminal there, for scripts: input to its end, output and error "
                                     "output apart (the default when this one has no terminal)")
        if command == "resume":
            sub.add_argument("-r", "--review-home", action="store_true",
                             help="show what changed in its HOME's start files since its last start; start nothing")
            sub.add_argument("--restore-home", action="store_true",
                             help="put back the text its HOME's start files had at its last start, as recorded "
                                  "(small text files only, never keys or tokens; links are never followed): asked "
                                  "file by file, or --yes; start nothing")
            sub.add_argument("--path", action="append", default=[], metavar="PATH",
                             help="with --restore-home: only this file (relative to the HOME; repeatable)")
            sub.add_argument("--yes", action="store_true", help="with --restore-home: put every file back unasked")
            sub.add_argument("-j", "--json", action="store_true", help="with --review-home or --restore-home: as JSON")
            sub.add_argument("-w", "--workspace", action="append", default=[], metavar="DIR",
                             help="start it with this directory added (at /workspaces/<name>; repeatable), kept for "
                                  "its later starts")
            sub.add_argument("-m", "--mount", action="append", default=[], metavar="SOURCE:DESTINATION[:ro|rw]",
                             help="start it with this mount added (read-only without :rw; repeatable), kept for "
                                  "its later starts")
            sub.add_argument("-M", "--mcp", action="append", default=[], metavar="NAME",
                             help="start it with this MCP server connected (repeatable; sandbox-ai mcp list), kept "
                                  "for its later starts")
            sub.add_argument("--restart", action="store_true",
                             help="a running start is stopped first (the agent continues its conversation)")
            sub.add_argument("--last-config", action="store_true",
                             help="start it with its project file (.sandbox-ai.json) as its last start read it - not "
                                  "as it is now, when it changed since (by its agent?) and is not trusted; for this "
                                  "start only")
            sub.add_argument("--fix-plan", action="store_true",
                             help="print as JSON what this resume lacks and what would fix each, as a start's "
                                  "--fix-plan does (with the options given here); nothing is saved, made or started")
            module("sessions").add_again_options(sub)
            module("sessions").add_kept_options(sub)
            sub.add_argument("--drop-option", action="append", default=[], metavar="OPTION[=VALUE]",
                             help="take an option out of its saved options: every value of a list option "
                                  "(--allow-host), or the one VALUE (--drop-option allow-host=example.org); a single "
                                  "one goes back to its default (repeatable)")
            sub.epilog = RESUME_OPTIONS
            sub.formatter_class = argparse.RawDescriptionHelpFormatter
    return p


RESUME_OPTIONS = """\
Any option of the launcher after NAME changes the start's saved options at this rebirth and for its later ones
(sandbox-ai resume NAME --gui --cpus 4 --allow-host example.org): an option with one value (--cpus, --memory, --gui,
--mode, --canaries ...) replaces the saved one, a list option (--allow-host, --env, --allow-pypi ...) adds its
value; --drop-option takes one out. The start gets the checks of a new start first (the administrator's policy,
the security mode, private locations, its project file's trust): refused, nothing changes. Not changed by a
rebirth: its name, HOME and backend, --config, and the workspaces (--workspace adds one)."""


def fix_plan_of(name, out=print, **resume):
    """`sandbox-ai resume NAME --fix-plan [OPTIONS]`: what its resume lacks, as JSON (sessions.resume_fix_plan); a
    start that is no kept session (a run: it is thawed or ended, never started again) lacks nothing."""
    entry = find(name)
    if entry.get("directory") and entry["kind"] != "mcp" and entry["state"] != "damaged":
        try:
            plan = module("sessions").resume_fix_plan(entry["id"], **resume)
        except ValueError as exc:
            # A refusal no fix lifts: said as JSON too ({"fixes": [], "error"}, as team start --fix-plan) - standard
            # output was empty, and the app had only text (audit r2, C17).
            out(json.dumps({"fixes": [], "error": launcher_printable(str(exc))}, indent=1))
            print(f"sandbox-ai resume: {launcher_printable(str(exc))}", file=sys.stderr)
            return 1
    else:
        fixes = launcher().FIXES
        plan = {"fixes": [], "questions": fixes.QUESTIONS[0], "mode": launcher().MODES.DEFAULT}
    out(json.dumps(plan, indent=1))
    return 0


def launcher_long_forms(argv):
    """ARGV of `resume NAME ...` with each short option of the launcher (-me 4g, -ru FILE, -wa) written as its long
    form, unless resume has that short option itself: argparse would read -me as resume's -m with the value "e".
    Words after "--" stay as they are."""
    if len(argv) < 2 or argv[0] != "resume":
        return argv
    own = set(parser()._subparsers._group_actions[0].choices["resume"]._option_string_actions)
    actions = None  # (the launcher's, loaded only for a short option resume has not: `resume nas:web` loaded it,
    #                  13 MiB and 50 ms, for nothing - performance round 0.2.92 cli p2)
    result, rest = list(argv[:2]), list(argv[2:])
    for index, token in enumerate(rest):
        if token == "--":
            result += rest[index:]
            break
        name, equals, value = token.partition("=")  # -me=4g too, as the launcher reads it
        if token.startswith("-") and not token.startswith("--") and name not in own:
            if actions is None:
                actions = launcher().option_actions() if hasattr(launcher(), "option_actions") else {}
            if name in actions:
                token = max(actions[name].option_strings, key=len) + equals + value
        result.append(token)
    return result


def pack_command(args, out=print, ask=None):
    """sandbox-ai gc --pack [--older-than DAYS] [--home NAME] [--dry-run] [--yes], or gc --unpack NAME: only that."""
    others = [option for option, given in (("--caches", args.caches), ("--images", args.images),
                                           ("--build-output", args.build_output), ("--toolchains", args.toolchains),
                                           ("--transcripts", args.transcripts is not None),
                                           ("--logs-older-than", args.logs_older_than is not None),
                                           ("--no-compact", args.no_compact), ("--usage", args.usage),
                                           ("--pack", args.pack and args.unpack)) if given]
    if others:
        raise ValueError(f"{'--unpack' if args.unpack else '--pack'} does only that: it goes without "
                         + ", ".join(others))
    statedirs, sessions = module("statedirs"), module("sessions")
    size, printable = statedirs.human, launcher_printable
    if args.unpack:
        if args.older_than is not None or args.home or args.dry_run or args.yes:
            raise ValueError("--unpack NAME goes without --older-than, --home, --dry-run and --yes")
        entry = find(args.unpack, entries(True, prune=False))
        with sessions.session_lock(entry["id"]):
            data = sessions.load(entry["id"])
            if not sessions.homepack().packed(sessions.session_dir(entry["id"])):
                raise ValueError(f"the HOME of {printable(entry['name'])} is not packed")
            found = sessions.unpack_home(entry["id"], data)
        if args.json:
            out(json.dumps({"unpacked": entry["name"], "entries": found.get("entries")}, indent=2))
        else:
            out(f"unpacked the HOME of {printable(entry['name'])} ({found.get('entries')} entries)")
        return 0
    chosen = pack_candidates(entries(True, prune=False), args.older_than, args.home)
    total = sum(statedirs.Scan().size(sessions.session_dir(entry["id"]) / "home") for entry in chosen)
    if args.json and (args.dry_run or not chosen):
        out(json.dumps({"dry_run": args.dry_run, "packed": [], "would_pack": [
            {"name": entry["name"], "id": entry["id"], "last_used": entry.get("last_used")} for entry in chosen],
            "bytes": total, "skipped": []}, indent=2))
        return 0
    if not chosen:
        out("nothing to pack" + (f": no stopped kept start is unused for more than {args.older_than} days and not "
                                 "packed yet" if args.older_than is not None else ": no stopped kept HOME that is "
                                                                                  "not packed yet"))
        return 0
    t = module("textout")
    if not args.json:
        out(f"{'would pack' if args.dry_run else 'to pack'}: {len(chosen)} HOME(s), {size(total)} - each becomes one "
            "compressed archive beside it and is unpacked again when the start is resumed")
        t.grid(["NAME", "LAST USED", "WORKSPACE"],
               [[printable(entry["name"]), t.ago(entry.get("last_used")), printable(entry.get("workspace") or "-")]
                for entry in chosen], out=out)
    if args.dry_run:
        return 0
    if not confirm(f"Pack these {len(chosen)} HOME(s)?", args.yes, ask):
        out("nothing packed")
        return 1
    result = pack_homes(chosen, out if not args.json else (lambda line: None))
    if args.json:
        out(json.dumps({"dry_run": False, **result}, indent=2))
    else:
        for item in result["packed"]:
            out(f"packed the HOME of {printable(item['name'])}: {size(item['bytes'])} into "
                f"{size(item['archive_bytes'])} ({printable(item['archive'])})")
        for item in result["skipped"]:
            out(f"left as it was: {printable(item['name'])}: {printable(item['reason'])}")
    return 1 if result["skipped"] and not result["packed"] else 0


def main(argv, out=print, ask=None, err=None):
    argv = launcher_long_forms(list(argv))
    shell_command = []
    if argv[:1] == ["shell"] and "--" in argv:  # what runs in the sandbox, taken as it is
        argv, shell_command = argv[:argv.index("--")], argv[argv.index("--") + 1:]
    args, extra = parser().parse_known_args(argv)
    if extra and args.command == "shell":
        print(f"sandbox-ai shell: a command goes after --: sandbox-ai shell NAME -- {shlex.join(extra)}",
              file=sys.stderr)
        return 2
    if extra and args.command != "resume":
        # the usual error for what it does not know - with the usage line of the command it was given to ("usage:
        # sandbox-ai list [-h] ..."), not that of every command of this file (cli review R3)
        made = parser()
        own = next((action.choices.get(args.command) for action in made._actions
                    if isinstance(action, argparse._SubParsersAction)), None)
        (own or made).error(f"unrecognized arguments: {' '.join(extra)}")
    try:
        if args.command == "rename":
            if args.codename and args.new is not None:  # the name given wins; said, not refused
                print(f"sandbox-ai rename: NEW given, so --codename is not used: the name is "
                      f"{launcher_printable(args.new)}", file=sys.stderr)
            return rename(args.old, args.new, out)
        if args.command == "gc":
            if args.older_than is not None and args.older_than < 0:
                raise ValueError("--older-than DAYS: 0 or more")
            if args.logs_older_than is not None and args.logs_older_than < 1:
                raise ValueError("--logs-older-than DAYS: 1 or more")
            if args.detail is not None and not args.usage:
                raise ValueError("--detail goes with --usage: sandbox-ai gc --usage --detail [NAME]")
            if args.keep_per_project is not None and args.keep_per_project < 1:
                raise ValueError("--keep-per-project N: 1 or more")
            if args.min_age is not None and (args.keep_per_project is None or args.min_age < 0):
                raise ValueError("--min-age DAYS (0 or more) goes with --keep-per-project N")
            if args.models and not args.caches:
                raise ValueError("--models goes with --caches: sandbox-ai gc --caches --models")
            if args.keep_per_project is not None and (args.older_than is not None or args.home):
                raise ValueError("--keep-per-project N counts a project's starts: it goes without --older-than "
                                 "(use --min-age DAYS for the age) and --home")
            if (args.models or args.keep_per_project is not None) and (
                    args.usage or args.check or args.pack or args.unpack or args.report):
                raise ValueError("--models and --keep-per-project remove: they go with --caches, --only and the "
                                 "other removing options, not with --usage, --report, --check, --pack or --unpack")
            if args.report:
                others = [option for option, given in (
                    ("--usage", args.usage), ("--detail", args.detail is not None), ("--dry-run", args.dry_run),
                    ("--caches", args.caches), ("--images", args.images), ("--build-output", args.build_output),
                    ("--toolchains", args.toolchains), ("--transcripts", args.transcripts is not None),
                    ("--compact-transcripts", args.compact_transcripts is not None), ("--pack", args.pack),
                    ("--unpack", args.unpack), ("--only", args.only), ("--yes", args.yes), ("--check", args.check),
                    ("--home", args.home), ("--older-than", args.older_than is not None),
                    ("--no-compact", args.no_compact), ("--logs-older-than", args.logs_older_than is not None)) if given]
                if others:
                    raise ValueError("--report removes nothing: it goes with --json and --color only, not with "
                                     + ", ".join(others))
                show_report(report(), out, args.json, colour_choice(args.color))
                return 0
            if args.usage and (args.pack or args.unpack or args.build_output or args.toolchains or args.home
                               or args.transcripts is not None or args.yes or args.check or args.only
                               or args.compact_transcripts is not None):
                raise ValueError("--usage removes nothing: it goes without --pack, --unpack, --build-output, "
                                 "--toolchains, --transcripts, --compact-transcripts, --only, --check, --home and "
                                 "--yes")
            if args.usage and args.detail is not None:
                if args.dry_run or args.caches or args.images or args.no_compact or args.older_than is not None \
                        or args.logs_older_than is not None:
                    raise ValueError("--usage --detail measures only: it goes without other options but --json and "
                                     "--color")
                show_usage_detail(usage_detail(args.detail or None), out, args.json, colour_choice(args.color))
                return 0
            if args.usage:
                if args.dry_run or args.caches or args.images or args.no_compact:
                    raise ValueError("--usage removes nothing: it goes without --dry-run, --caches, --images and "
                                     "--no-compact")
                show_usage(usage(args.older_than, args.logs_older_than), out, args.json, colour_choice(args.color))
                return 0
            if args.check:
                others = [option for option, given in (
                    ("--caches", args.caches), ("--images", args.images), ("--build-output", args.build_output),
                    ("--toolchains", args.toolchains), ("--transcripts", args.transcripts is not None),
                    ("--compact-transcripts", args.compact_transcripts is not None), ("--pack", args.pack),
                    ("--unpack", args.unpack), ("--only", args.only), ("--yes", args.yes),
                    ("--older-than", args.older_than is not None), ("--no-compact", args.no_compact),
                    ("--logs-older-than", args.logs_older_than is not None)) if given]
                if others or len(args.home) > 1:
                    raise ValueError("--check lists, it removes nothing itself: it goes with --home NAME (one), "
                                     "--dry-run, --json and --color only" + (f", not {', '.join(others)}"
                                                                              if others else ""))
                checked = storage_check(args.home[0] if args.home else None, args.dry_run)
                show_check(checked, out, args.json, colour_choice(args.color))
                done = None if args.json or args.dry_run else check_offered(checked)
                return done or 0
            if args.pack or args.unpack:
                if args.only or args.compact_transcripts is not None:
                    raise ValueError(f"{'--unpack' if args.unpack else '--pack'} does only that: it goes without "
                                     + ("--only" if args.only else "--compact-transcripts"))
                return pack_command(args, out, ask)
            kinds = [kind for kind, wanted in (("build", args.build_output), ("toolchains", args.toolchains),
                                               ("transcripts", args.transcripts is not None)) if wanted]
            if args.transcripts is not None and args.transcripts < 1:
                raise ValueError("--transcripts DAYS: 1 or more")
            compact_days = args.compact_transcripts
            if compact_days is not None and compact_days < 1:
                raise ValueError("--compact-transcripts DAYS: 1 or more (the newest of a conversation is never taken)")
            logs_days = args.logs_older_than
            if args.home and not (kinds or args.caches or compact_days is not None or logs_days is not None):
                raise ValueError("--home goes with --caches, --build-output, --toolchains, --transcripts, "
                                 "--compact-transcripts, --logs-older-than, --check or --pack")
            if args.only and not (kinds or args.caches or args.images or compact_days is not None
                                  or logs_days is not None or args.keep_per_project is not None):
                raise ValueError("--only goes with what it does: --caches, --build-output, --toolchains, --transcripts, "
                                 "--compact-transcripts, --images, --logs-older-than or --keep-per-project")
            if args.only and (args.older_than is not None or args.no_compact):
                raise ValueError("--only does what the options name and nothing else: it goes without --older-than "
                                 "and --no-compact")
            if args.yes and not (kinds or args.caches or compact_days is not None or logs_days is not None
                                 or args.keep_per_project is not None) and args.images not in ("old", "prune"):
                raise ValueError("--yes goes with --build-output, --toolchains, --transcripts, --compact-transcripts, "
                                 "--caches, --logs-older-than, --keep-per-project, --images=old|prune or --pack")
            if args.images in ("old", "prune") and not args.dry_run and not args.yes:
                plan = image_plan(args.images)
                if plan:
                    show_image_plan(plan, "would remove", out)
                    if not confirm("Remove these images (podman image rm, never forced)?", ask=ask):
                        out("nothing removed")
                        return 1
            if kinds and not args.dry_run and not args.yes:
                planned = clear_home_kinds(chosen_homes(entries(True, prune=False), args.home), kinds,
                                           args.transcripts, dry_run=True)
                if planned:
                    show_home_items(planned, "would remove", out)
                    if not confirm("Remove these (they are gone for good; gc then does the rest)?", ask=ask):
                        out("nothing removed")
                        return 1
            if args.models and not args.dry_run and not args.yes:
                planned = [item for item in clear_caches(chosen_homes([e for e in entries(True, prune=False)
                                                                       if e.get("kind") != "mcp"], args.home),
                                                         True, models=True)
                           if item["path"] in module("statedirs").MODELS]
                if planned:
                    show_cache_plan(planned, "would remove", out)
                    if not confirm("Remove these downloaded models (fetched again by their tools, which can be "
                                   "slow and large)?", ask=ask):
                        out("nothing removed")
                        return 1
            confirmed = None  # (the ids of the starts shown and agreed to: only these go)
            if args.keep_per_project is not None and not args.dry_run and not args.yes:
                planned = prune_projects(entries(True, prune=False), args.keep_per_project,
                                         args.min_age if args.min_age is not None else KEEP_MIN_AGE_DAYS, True)
                confirmed = {item["id"] for item in planned}
                if planned:
                    show_pruned(planned, "would remove", out)
                    if not confirm("Remove these kept starts with their HOME - their conversations and memory too, "
                                   "for good?", ask=ask):
                        out("nothing removed")
                        return 1
            if compact_days is not None and not args.dry_run and not args.yes:
                planned = compact_transcripts(chosen_homes([entry for entry in entries(True, prune=False)
                                                            if entry.get("kind") != "mcp"], args.home),
                                              compact_days, dry_run=True)
                if planned:
                    size = module("statedirs").human
                    out(f"would compact the transcripts older than {compact_days} days in place (gzip; read as "
                        "before):")
                    module("textout").grid(
                        ["START", "STATE", "FILES", "SIZE", "FREES"],
                        [[launcher_printable(item["name"]), item.get("state") or "?", str(item["files"]),
                          size(item["bytes"]), "about " + size(item["saved"])] for item in planned],
                        right={2, 3, 4}, out=out)
                    if not confirm("Compact these (each is read back and compared before the original goes)?",
                                   ask=ask):
                        out("nothing compacted")
                        return 1
            collected = gc(args.older_than, args.dry_run, compact=not args.no_compact, caches=args.caches,
                           images=args.images, logs_days=logs_days, kinds=kinds,
                           transcripts_days=args.transcripts, homes=args.home, compact_days=compact_days,
                           only=args.only, models=args.models, keep_per_project=args.keep_per_project,
                           **({} if confirmed is None else {"only_ids": confirmed}),
                           **({} if args.min_age is None else {"min_age": args.min_age}))
            show_gc(collected, out, args.json)
            if any(disk_full_kept(collected).values()):
                if args.json:  # (the app and the web page say the error, not "applied": the words on stderr)
                    show_disk_full(collected, lambda line: print(line, file=sys.stderr), False)
                return 1  # (the images stayed: the disk is full)
            return 0
        if args.command == "shell":
            return shell(args.name, shell_command, False if args.no_tty else None, out)
        if getattr(args, "user", None) is not None and (args.command == "stop" or getattr(args, "history", None)):
            # (sandbox-ai's dispatcher runs another user's as that user, main.py; here only one's own name is left)
            raise ValueError(f"--user {launcher_printable(args.user)}: another user's start is reached through "
                             f"sandbox-ai {args.command} (as root): sandbox-ai {args.command} --user USER ...")
        if args.command == "stop" and (args.all or args.name is None):
            if args.all == (args.name is not None) or (args.yes and not args.all):
                raise ValueError("stop takes NAME, or --all (with --yes: without asking)")
            return stop_all(out, wait=args.wait, yes=args.yes, **({} if args.keep is None else {"keep": args.keep}))
        if args.command == "stop" and args.yes:
            raise ValueError("--yes goes with --all")
        if args.command == "attach" and getattr(args, "agent", None):
            spec = importlib.util.spec_from_file_location("sandbox_agents_live_for_starts", HERE / "agents_live.py")
            agents_live = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(agents_live)
            return agents_live.attach(args.name, args.agent)
        if args.command in ("attach", "pause", "resume", "stop", "delete"):
            review, restore = getattr(args, "review_home", False), getattr(args, "restore_home", False)
            if getattr(args, "json", False) and not (review or restore):
                raise ValueError("--json goes with --review-home or --restore-home")
            if review and restore:
                raise ValueError("--review-home shows, --restore-home puts back: one at a time")
            if (getattr(args, "path", None) or (args.command == "resume" and args.yes)) and not restore:
                raise ValueError("--path and --yes go with --restore-home")
            if getattr(args, "fix_plan", False) and (review or restore):
                raise ValueError("--fix-plan goes without --review-home and --restore-home")
            if (review or restore) and (getattr(args, "workspace", None) or getattr(args, "mount", None)
                                        or getattr(args, "mcp", None) or getattr(args, "restart", False)
                                        or getattr(args, "drop_option", None) or getattr(args, "last_config", False)
                                        or extra):
                raise ValueError(f"{'--review-home' if review else '--restore-home'} starts nothing: it goes without "
                                 "--workspace, --mount, --mcp, --restart, --last-config and other options")
            kept_choice = module("sessions").kept_choice(args) if args.command == "resume" else None
            if args.command == "stop":  # what it got during its run, into its project file: asked or as set
                keep_module().at_stop(args.name, decision=args.keep, out=out)
            if getattr(args, "fix_plan", False):
                return fix_plan_of(args.name, out, workspaces=args.workspace, mounts=args.mount, mcp=args.mcp,
                                   options=extra, dropped=args.drop_option, last_config=args.last_config,
                                   restart=args.restart)
            return act(args.command, args.name, out, wait=getattr(args, "wait", None), yes=getattr(args, "yes", False),
                       review=review, as_json=getattr(args, "json", False),
                       workspaces=getattr(args, "workspace", []), mounts=getattr(args, "mount", []),
                       restart=getattr(args, "restart", False), mcp=getattr(args, "mcp", []), options=extra,
                       dropped=getattr(args, "drop_option", []), restore=restore, paths=getattr(args, "path", []),
                       again=module("sessions").again_choice(args) if args.command == "resume" else None,
                       **({"last_config": True} if getattr(args, "last_config", False) else {}),
                       **({"take_kept": kept_choice} if kept_choice is not None else {}),
                       **({"artex_data": args.artex_data} if getattr(args, "artex_data", None) else {}),
                       **({"damaged": True} if getattr(args, "damaged", False) else {}))
        if args.folders:
            if args.history or args.flat or args.all or args.stopped or args.mcp or args.all_users or \
                    args.user is not None:
                raise ValueError("--folders goes without --history, --flat, --all, --stopped, --mcp, --all-users and "
                                 "--user (it lists the folders of your running and kept starts)")
            show_folders(folders(), out, args.json)
            return 0
        colour = colour_choice(args.color)
        if args.all_users or args.user is not None:  # root: every user's starts, each user's state read as data
            if args.history or args.flat:
                raise ValueError(f"{'--history' if args.history else '--flat'} goes without --all-users and --user "
                                 "(another user's history: sandbox-ai list --history USER:NAME)")
            return module("allusers").list_command(args, out, colour, own=lambda include_all: [
                {"user": module("allusers").myself() or "root", "uid": os.geteuid(), **entry}
                for entry in entries(include_all)])
        if args.history:
            return show_history(args.history, out, args.json, colour)
        if args.watch or args.since is not None or args.timeout is not None:
            if not (args.watch and args.json):
                raise ValueError("--since and --timeout belong to --watch, which goes with --json")
            found, stamp = watched_entries(args.since, args.timeout, args.all)
            out(json.dumps({"stamp": stamp, "entries": found}, indent=2))
            return 0
        found = entries(args.all)
        found = with_marks(found) if args.json else with_load(module("image_refresh").marked(found))
        if args.json or args.all:  # --json: everything, as before (scripts, the app, the web interface)
            show(found, out, args.json, colour, args.flat, trunc=not args.no_trunc)
        else:
            listed_, hidden = shown_filter(found, stopped=args.stopped, mcp=args.mcp)
            show(listed_, out, False, colour, args.flat, trunc=not args.no_trunc, hidden=hidden)
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        # (a full file system named, with its room - not "[Errno 28] No space left on device: PATH"); ERR: where it
        # goes for a command that calls this one (agents add --restart: into its own answer), else standard error
        (err or (lambda line: print(module("textout").message(line, stream=sys.stderr, error=True), file=sys.stderr)))(
            f"sandbox-ai {args.command}: {launcher().full_text(exc) or exc}")
        return 1
    return 0
