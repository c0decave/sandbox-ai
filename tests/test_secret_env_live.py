"""sandbox-ai secrets give RUN NAME --env: a secret's real value as a variable for a running sandbox's new shells, as
--secret-env gives it at a start - against test_net's real control socket (its supervisor is runtime.control_server in
a thread of this process). The value goes from the secret store over the control socket into every redaction list of
the supervisor (runtime.LIVE_SECRETS), the proxy's secret guard, the run's record (the activity log redacts by it) and
only then into the file new shells read; it is in no output, log, argv, history, report or exception text (a test
greps everything the run wrote); revoke takes it from new shells; the start's refusals hold."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_keep import keep, run  # noqa: F401  (fixtures: the run, its project file)
from test_net import fake_resolver, net, no_login_runtime, rt, sandbox  # noqa: F401
from runtime_source import runtime_source  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
VALUE = "sk-live-Zq81tFvW0pX3nRk7Lm2Ys9Dh"  # the secret's value: nowhere but where it belongs
VARIABLE = "OPENAI_API_KEY"


def load(name):
    spec = importlib.util.spec_from_file_location(f"secret_env_test_{name}", ROOT / f"sandbox/{name}.py")
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def live(run, tmp_path, monkeypatch):  # noqa: F811
    """secret_env_live with test_net's net (and its starts), the secret OPENAI kept in the files; every process this
    test would start recorded (none may carry the value)."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    module = load("secret_env_live")
    module._modules["net"] = net
    module.module("starts")._modules["net"] = net
    monkeypatch.setitem(sys.modules, "sandbox_ai_secret_env_live", module)
    net.launcher().load_secret_store_module().store().set("OPENAI", VALUE)
    monkeypatch.setattr(rt, "LIVE_SECRETS", rt.LiveSecrets())
    started = []
    real = subprocess.Popen.__init__

    def popen(self, args, *a, **k):
        started.append(list(args) if isinstance(args, (list, tuple)) else [str(args)])
        return real(self, args, *a, **k)
    monkeypatch.setattr(subprocess.Popen, "__init__", popen)
    session = Path(run["record"]["session_dir"])
    return {"module": module, "run": run, "session": session, "started": started}


def rewrite(run, **fields):  # noqa: F811
    path = run["dir"] / "run.json"
    data = {**json.loads(path.read_text()), **fields}
    path.write_text(json.dumps(data))
    run["record"].update(fields)


def test_the_value_reaches_new_shells_and_every_redaction_list_first(live):
    m, session = live["module"], live["session"]
    before = rt.LIVE_SECRETS.hold(rt.RedactedValues(["an-earlier-value"]))  # (a list made at the start)
    attribution = rt.Attribution()
    result = m.give("codex-1234abcd", "OPENAI", VARIABLE)
    assert result["name"] == VARIABLE and VALUE not in json.dumps(result)
    assert "new shells" in result["message"] and "own environment cannot change" in result["message"]
    shell = session / m.SHELL_FILE
    assert shell.stat().st_mode & 0o777 == 0o600
    out = subprocess.run(["sh", "-c", f'. "{shell}"; printf %s "${VARIABLE}"'], capture_output=True, text=True)
    assert out.stdout == VALUE, "a new shell has it"
    # the supervisor's redaction lists: the ones made before, and every one made later
    assert VALUE in rt.LIVE_SECRETS.values and VALUE in before.values and VALUE in attribution.values
    assert VALUE in rt.McpGateway({}, open(os.devnull, "w")).values  # noqa: SIM115
    # the run's record (what the activity log redacts by) and the names for `sandbox-ai untrusted`
    assert [e["name"] for e in m.given(live["run"]["record"])] == [VARIABLE]
    assert json.loads((session / m.NAMES_FILE).read_text()) == {"names": [VARIABLE]}
    assert (live["run"]["dir"] / m.RECORD_FILE).stat().st_mode & 0o777 == 0o600


def test_env_sh_reads_the_file_and_untrusted_never_gets_it(live, tmp_path):
    toolchains = load("toolchains")
    assert toolchains.SECRET_ENV_FILE == rt.LIVE_SECRET_FILE
    assert Path(rt.LIVE_SECRET_FILE).parent == rt.SESSION_CONFIG.parent == rt.LIVE_SECRET_NAMES.parent, \
        "beside config.json, where a start puts --secret-env (and out of reach of sandbox-ai untrusted: /sandbox)"
    assert "/sandbox" in rt.UNTRUSTED_SYSTEM
    folder = tmp_path / "toolchains"
    toolchains.write_session(folder, [])
    assert (folder / "env.sh").read_text().rstrip().endswith(f"[ -r {rt.LIVE_SECRET_FILE} ] && . "
                                                             f"{rt.LIVE_SECRET_FILE}")
    m = live["module"]
    m.give("codex-1234abcd", "OPENAI", VARIABLE)
    config = live["session"] / "config.json"
    config.write_text(json.dumps({"secret_names": []}))
    shown = []
    assert rt.untrusted(["--check", "--", "true"], environ={"HOME": "/root", VARIABLE: VALUE, "PATH": "/usr/bin"},
                        out=shown.append, config=str(config)) in (0, 126)
    if shown and shown[0].startswith("{"):
        assert VARIABLE in json.loads(shown[0])["environment_dropped"]
    kept = rt.untrusted_environment({VARIABLE: VALUE, "X": "1"},
                                    tuple(json.loads((live["session"] / m.NAMES_FILE).read_text())["names"]))
    assert kept == {"X": "1"}


def test_the_secret_guard_registers_it_for_its_hosts(live, tmp_path, monkeypatch):
    proxy = tmp_path / "proxy-run"
    proxy.mkdir()
    monkeypatch.setattr(rt, "PROXY_RUN", proxy)
    rewrite(live["run"], proxy=True)
    live["module"].give("codex-1234abcd", "OPENAI", VARIABLE)
    values = json.loads((proxy / rt.SECRET_ADDED).read_text())["values"]
    assert [v["id"] for v in values] == [f"env:{VARIABLE}"]
    guard = net.launcher().load_secret_guard_module()
    assert values[0]["hosts"] == guard.env_hosts(VARIABLE) and any(VALUE in form for form, _ in values[0]["forms"])


def test_a_guard_that_cannot_be_told_gives_nothing_to_the_shells(live):
    rewrite(live["run"], proxy=True)  # (the proxy's directory is not there: the guard is not told)
    with pytest.raises(ValueError, match="secret guard"):
        live["module"].give("codex-1234abcd", "OPENAI", VARIABLE)
    assert not (live["session"] / live["module"].SHELL_FILE).exists()
    assert live["module"].given(live["run"]["record"]) == [], "not listed as given"


def test_the_value_is_in_nothing_the_run_wrote_but_where_it_belongs(live, tmp_path, capsys):
    """Everything below the test's folders after give, list, revoke and the activity's record of it: the value only in
    the secret store, the shells' file, the run's record (both 0600) - nowhere else, in no form."""
    m = live["module"]
    secrets = load("secret_store")
    secrets._net = net
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    rewrite(live["run"], log_dir=str(log_dir), name="codex-1234abcd")
    lines = []
    assert secrets.main(["give", "codex-1234abcd", "OPENAI", "--env", "--as", VARIABLE], out=lines.append) == 0
    assert secrets.main(["list", "--run", "codex-1234abcd"], out=lines.append) == 0
    assert secrets.main(["list", "--run", "codex-1234abcd", "--json"], out=lines.append) == 0
    assert secrets.main(["revoke", "codex-1234abcd", VARIABLE], out=lines.append) == 0
    captured = capsys.readouterr()
    said = "\n".join(lines) + captured.out + captured.err
    assert VARIABLE in said and VALUE not in said
    assert "variables given during the run" in said and '"variables"' in said, said
    forms = {VALUE, VALUE[::-1], __import__("base64").b64encode(VALUE.encode()).decode()}
    allowed = {live["session"] / m.SHELL_FILE, live["run"]["dir"] / m.RECORD_FILE}
    store = Path(os.environ["XDG_DATA_HOME"])
    found = []
    for top in (tmp_path, live["run"]["dir"], Path(os.environ["XDG_STATE_HOME"])):
        for path in top.rglob("*"):
            if not path.is_file() or path in allowed or store in path.parents or path.is_symlink():
                continue
            with open(path, "rb") as stream:
                data = stream.read(8 << 20).decode("utf-8", "replace")
            if any(form in data for form in forms):
                found.append(str(path))
    assert found == [], "the value where it does not belong"
    assert not any(VALUE in " ".join(map(str, argv)) for argv in live["started"]), "never on a command line"
    # what is written of it: the name
    history = "\n".join(p.read_text() for p in (Path(os.environ["XDG_STATE_HOME"])).rglob("*.jsonl"))
    assert VARIABLE in history or (log_dir / "activity.jsonl").exists()


def test_revoke_takes_it_from_new_shells_and_the_lists_keep_the_value(live):
    m = live["module"]
    m.give("codex-1234abcd", "OPENAI", VARIABLE)
    result = m.revoke("codex-1234abcd", "OPENAI")  # (by the secret's name too)
    assert result["names"] == [VARIABLE] and VALUE not in json.dumps(result)
    shell = live["session"] / m.SHELL_FILE
    out = subprocess.run(["sh", "-c", f'. "{shell}"; printf %s "${{{VARIABLE}:-unset}}"'], capture_output=True,
                         text=True)
    assert out.stdout == "unset"
    assert VALUE in rt.LIVE_SECRETS.values, "a value given once is still redacted"
    assert m.shown(live["run"]["record"]) == [{"name": VARIABLE, "secret": "OPENAI", "since": m.given(
        live["run"]["record"])[0]["since"], "revoked": True}]
    with pytest.raises(ValueError, match="no variable"):
        m.revoke("codex-1234abcd", VARIABLE)
    m.give("codex-1234abcd", "OPENAI", VARIABLE)  # (given again after a revoke)
    assert not m.shown(live["run"]["record"])[-1]["revoked"]


@pytest.mark.parametrize("change, secret, variable, words", [
    ({}, "MISSING", None, "no secret MISSING"),
    ({}, "OPENAI", "HOME", "Sandbox-owned variable"),
    ({"start_options": ["--env", VARIABLE]}, "OPENAI", VARIABLE, "has the variable"),
    ({"start_options": ["--api-key", f"api.openai.com={VARIABLE}"]}, "OPENAI", VARIABLE, "has the variable"),
    ({"mode": {"name": "paranoid", "refuses": ["--secret-env"]}}, "OPENAI", VARIABLE, "widens the security mode"),
    ({}, "OPENAI", "bad-name", "letters, digits"),
])
def test_what_a_start_refuses_is_refused(live, change, secret, variable, words):
    if change:
        rewrite(live["run"], **change)
    with pytest.raises(ValueError, match=words):
        live["module"].give("codex-1234abcd", secret, variable)
    assert not (live["session"] / live["module"].SHELL_FILE).exists()
    assert VALUE not in rt.LIVE_SECRETS.values, "refused before the value was read or sent"


def test_the_policy_forbids_it_in_the_command_and_the_supervisor(live, monkeypatch):
    l = net.launcher()
    monkeypatch.setattr(l, "load_policy", lambda: {"forbid": ["--secret-env"]})
    with pytest.raises(ValueError, match="administrator's policy"):
        live["module"].give("codex-1234abcd", "OPENAI", VARIABLE)
    assert VALUE not in rt.LIVE_SECRETS.values
    assert rt.LiveSecrets().add(["short"]) == 0  # (fewer than 6 characters: never a redaction, as at a start)
    source = runtime_source()
    op = source[source.index('if request.get("op") == "secret-env":'):]
    op = op[:op.index("continue")]
    assert '"--secret-env" in forbid' in op and 'mode.get("refuses")' in op, "the supervisor checks it too"


def test_an_older_supervisor_offers_the_restart(live):
    def older(directory, request, **kw):
        raise ValueError("unknown op secret-env")
    with pytest.raises(ValueError) as refused:
        live["module"].give("codex-1234abcd", "OPENAI", VARIABLE, asker=older)
    assert refused.value.code == "restart"
    assert refused.value.restart == ["resume", "codex-1234abcd", "--restart", "--secret-env", f"{VARIABLE}=OPENAI"]


def test_the_activity_log_redacts_a_value_given_after_its_start(tmp_path):
    activity = load("activity")
    record = tmp_path / activity.LIVE_SECRETS_FILE
    learnt = []
    plain = "correct-horse-battery-77"  # (no token's shape: only the value itself redacts it)
    redact = activity.Redactor(["start-value-123"], live=record, learn=learnt.append)
    assert redact(f"echo {plain}") == f"echo {plain}"
    record.write_text(json.dumps({"version": 1, "given": [{"name": VARIABLE, "value": plain, "revoked": True}]}))
    redact.refresh()
    assert plain not in redact(f"echo {plain}") and learnt == [plain]
    assert activity.LIVE_SECRETS_FILE == load("secret_env_live").RECORD_FILE


def test_the_intro_names_the_variable_never_its_value(live):
    m = live["module"]
    m.give("codex-1234abcd", "OPENAI", VARIABLE)
    intro = load("intro")
    state = intro.current(live["run"]["record"], {}, loaders={"variables": m.shown})
    text = intro.text(state)
    assert f"`{VARIABLE}`" in text and VALUE not in text and "/opt/toolchains/env.sh" in text


def test_review24_two_gives_at_once_keep_both_variables(live, tmp_path, monkeypatch):
    """Review 24h: give writes the run's record (what the activity log redacts by) and the shells' file from the list it
    read before telling the secret guard; a second give that ended in between was overwritten - its variable gone from
    new shells and its value from the activity log's redaction. Two at once (two answers of the app, two terminals)
    keep both."""
    proxy = tmp_path / "proxy-run"
    proxy.mkdir()
    monkeypatch.setattr(rt, "PROXY_RUN", proxy)
    rewrite(live["run"], proxy=True)
    m = live["module"]
    other = "ghp_" + "SecondValue0000111122223333"  # (in two pieces: no token-shaped text in the repository)
    net.launcher().load_secret_store_module().store().set("GITHUB", other)
    import threading
    done, second = [], []

    def asker(directory, request, *args, **kwargs):
        if request.get("op") == "secret-values" and not second:  # (the other one meanwhile: given whole, or waiting)
            second.append(threading.Thread(target=lambda: done.append(m.give("codex-1234abcd", "GITHUB",
                                                                               "GH_TOKEN"))))
            second[0].start()
            second[0].join(3)
        return net.ask(directory, request, *args, **kwargs)
    m.give("codex-1234abcd", "OPENAI", VARIABLE, asker=asker)
    second[0].join(30)
    assert done, "the second give ended"
    given = {e["name"]: e for e in m.given(live["run"]["record"])}
    assert set(given) == {VARIABLE, "GH_TOKEN"} and not any(e["revoked"] for e in given.values()), given
    shell = (live["session"] / m.SHELL_FILE).read_text()
    assert f"export {VARIABLE}=" in shell and "export GH_TOKEN=" in shell


def test_review2_a_write_for_the_shells_that_fails_gives_nothing_and_says_so(live, monkeypatch):
    """give_locked's last step wrote the run's record (the variable as given), then the names, then the shells' file:
    one that failed (the disk full) left the variable listed as given - and refused to a second give as "the run has
    it already" - with the shells without it, and an OSError text as the only word. It is taken back to "revoked"."""
    m = live["module"]
    real = m.write_private

    def failing(path, text, mode=0o600):
        if path.name == m.SHELL_FILE:
            raise OSError(28, "No space left on device")
        return real(path, text, mode)
    monkeypatch.setattr(m, "write_private", failing)
    with pytest.raises(m.Refused, match="not given.*No space left"):
        m.give("codex-1234abcd", "OPENAI", VARIABLE)
    assert all(e["revoked"] for e in m.given(live["run"]["record"])), "listed as not given"
    monkeypatch.setattr(m, "write_private", real)
    assert m.give("codex-1234abcd", "OPENAI", VARIABLE)["name"] == VARIABLE, "a second try is not refused"
    assert VALUE not in json.dumps(m.shown(live["run"]["record"]))


def test_review2_a_keep_that_fails_after_the_give_still_records_the_give(live, monkeypatch):
    """--keep writes the project's file last, after the variable reached the shells: its failure raised out of give,
    before the start's history, the run's report and the intro knew of the variable that was given."""
    m = live["module"]
    real = m.net().keep_in_project

    def keep_in_project(record, words, write=True):
        if write:
            raise ValueError("the project's .sandbox-ai.json cannot be written")
        return real(record, words, write=write)
    monkeypatch.setattr(m.net(), "keep_in_project", keep_in_project)
    result = m.give("codex-1234abcd", "OPENAI", VARIABLE, keep=True)
    assert result["kept"] is False and any("cannot be written" in note for note in result["notes"])
    assert [e["name"] for e in m.given(live["run"]["record"])] == [VARIABLE]
    run = json.loads((live["run"]["dir"] / "run.json").read_text())
    assert any(item.get("name") == VARIABLE for item in run.get("components_added", []))


def test_review2_a_temporary_file_left_by_a_killed_process_of_the_same_pid_refuses_nothing(live):
    """The writes of the shells' files and the run's record used a temporary named by the PID alone, made with O_EXCL: one
    left behind by a process that was killed between the open and the rename (and holding the secret) refused every later
    write of a process that got the same PID."""
    m = live["module"]
    target = live["session"] / m.SHELL_FILE
    leftover = target.with_name(f".{target.name}.{os.getpid()}")
    leftover.write_text("a killed write's leftover")
    m.write_private(target, "export A=1\n")
    assert target.read_text() == "export A=1\n" and leftover.exists()


# --- net show lists the variables too: Approvals > Allowed now shows and revokes them (the user, 2026-12-01) ------------

def test_net_show_lists_the_variables_given_while_it_runs_by_name_never_their_value(live, capsys):
    from test_net import run_net
    m = live["module"]
    status, lines = run_net(["show", "--json"])
    assert "variables" not in json.loads("\n".join(lines)), "none given: the document is as it was"
    m.give("codex-1234abcd", "OPENAI", VARIABLE)
    status, lines = run_net(["show", "--json"])
    shown = json.loads("\n".join(lines))
    assert status == 0 and shown["variables"] == [{"name": VARIABLE, "secret": "OPENAI"}]
    assert VALUE not in "\n".join(lines)
    status, lines = run_net(["show"])
    text = "\n".join(lines)
    assert "Variables given during this run" in text and VARIABLE in text and "OPENAI" in text and VALUE not in text
    assert "secrets revoke" in text
    # taken back: no longer listed (a revoked one is gone from new shells already)
    m.revoke("codex-1234abcd", "OPENAI")
    status, lines = run_net(["show", "--json"])
    assert "variables" not in json.loads("\n".join(lines))
