"""Review 0.2.92, area launcher, round 1: the findings fixed (docs/reviews/092/launcher-r1.md)."""
import json

import pytest

import test_mcp as tm
from test_mcp import isolated  # noqa: F401  (fixture)

m, s = tm.m, tm.s

REMOTE = {"remote": {"url": "https://mcp.example.org/mcp", "transport": "http", "login": "none"},
          "endpoint": "https://mcp.example.org/mcp", "network": "none",
          "description": "remote MCP server at https://mcp.example.org/mcp"}


def write_servers(servers):
    config = m.config_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(json.dumps(servers))


# F1 (hand-over of mcp r1, K1): a start's --mcp-limits for a server reached at its endpoint (remote, Burp host mode,
# x64dbg) made an instance of its own (open1.4f3c88e2, its own relay) with limits that nothing holds - no container
# of it runs - and the dry run's plan said "limits: 8g, 10 CPUs". `mcp set` refuses them (mcp r1 F1); a start says
# so and runs the server as it is (a saved start or board that carries them still starts).

def test_limits_of_a_start_for_an_endpoint_server_make_no_instance(monkeypatch):
    name, definition = m.instance_for("open1", REMOTE, {"memory": "1g", "cpus": "2"})
    assert (name, definition) == ("open1", REMOTE)


def test_a_dry_run_says_an_endpoint_server_takes_no_limits(monkeypatch, capsys):
    write_servers({"open1": REMOTE})
    monkeypatch.setattr(s, "load_mcp_module", lambda: m)
    s.main(["codex", "--mcp", "open1", "--mcp-limits", "open1:memory=1g", "--dry-run"])
    captured = capsys.readouterr()
    plan = json.loads(captured.out)["mcp"]
    assert plan[0]["instance"] == "open1" and plan[0]["limits"] is None and not plan[0]["own_limits"]
    assert "--mcp-limits open1: open1 is reached at its endpoint (https://mcp.example.org/mcp)" in captured.err
    assert "its limits are not used" in captured.err


# F2: two --mount at one destination - a preset's (--preset forensics: {evidence}:/mnt/evidence:ro) and the command
# line's own, which the preset's docs say wins - were both handed on: Podman refuses "duplicate mount destination"
# deep in the start, Bubblewrap took the later one quietly, the intro listed /mnt/evidence twice (ro and rw).

def test_the_later_mount_of_one_destination_wins(tmp_path, capsys):
    first, second, other = (tmp_path / name for name in ("first", "second", "other"))
    for folder in (first, second, other):
        folder.mkdir()
    s.main(["codex", "--mount", f"{first}:/mnt/a:ro", "--mount", f"{other}:/mnt/b:ro",
            "--mount", f"{second}:/mnt/a:rw", "--dry-run"])
    plan = json.loads(capsys.readouterr().out)
    assert plan["mounts"] == [f"{other}:/mnt/b:ro", f"{second}:/mnt/a:rw"]


def test_later_mounts_win_keeps_what_does_not_parse():
    assert s.later_mounts_win(["x", "x", "/h:/mnt/a:ro", "sshfs://u@host:22/p:/mnt/a:rw"]) == \
        ["x", "x", "sshfs://u@host:22/p:/mnt/a:rw"]


# F3: a --mount on sandbox-ai's /opt/toolchains (every start mounts it: the wrappers, env.sh, the CPU count's cpus.sh)
# was taken: Podman refuses the second mount at that destination; one below it needs a mount point in a read-only
# folder.

@pytest.mark.parametrize("dest", ["/opt/toolchains", "/opt/toolchains/mine"])
def test_a_mount_on_the_toolchains_folder_is_refused(tmp_path, dest):
    with pytest.raises(ValueError, match="/opt/toolchains is sandbox-ai's .* mount it elsewhere, e.g. /opt/NAME"):
        s.main(["codex", "--mount", f"{tmp_path}:{dest}:ro", "--dry-run"])


# F4: a start with --copy (or --auth-file, --import-codex-auth) could never be resumed: the kept start's HOME (its
# --state-dir) has the file from the first start, and copy_private refused "Refusing to overwrite existing sandbox
# file: .npmrc; omit --copy-auth/--copy when reusing state" - options the human cannot drop from a kept start. Now
# the reused HOME's file is kept, as a login there is with --copy-auth.

@pytest.fixture
def own_home(tmp_path, monkeypatch):
    for name, folder in (("HOME", "home"), ("XDG_CACHE_HOME", "cache")):
        (tmp_path / folder).mkdir(exist_ok=True)
        monkeypatch.setenv(name, str(tmp_path / folder))


def test_a_reused_home_keeps_its_copy(tmp_path, own_home):
    source = tmp_path / "npmrc"
    source.write_text("registry=first\n")
    home = tmp_path / "kept-home"
    home.mkdir(mode=0o700)
    argv = ["codex", "--no-auth", "--copy", f"{source}:.npmrc", "--state-dir", str(home)]
    assert s.prepare_home(s.parse_args(argv), home) == [(source, ".npmrc")]
    (home / ".npmrc").write_text("registry=the agent's\n")
    assert s.prepare_home(s.parse_args(argv), home) == []  # the resume: no refusal, nothing overwritten
    assert (home / ".npmrc").read_text() == "registry=the agent's\n"


def test_a_copy_into_a_new_home_still_refuses_a_link_on_its_way(tmp_path, own_home):
    source = tmp_path / "npmrc"
    source.write_text("x\n")
    home = tmp_path / "home2"
    home.mkdir(mode=0o700)
    (home / ".config").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="symlink"):
        s.prepare_home(s.parse_args(["codex", "--no-auth", "--copy", f"{source}:.config/x"]), home)


# F5: a --copy that the start refuses (no colon, a destination outside the HOME, a source that is not there) passed
# the dry run - the app's and the Board's check - and was refused only after the VPN and the MCP servers were up.

@pytest.mark.parametrize("value, match", [("NOFILE", "give SRC:HOME_RELATIVE_DEST"),
                                          ("{src}:/etc/x", "relative to it"), ("{src}:../x", "relative to it"),
                                          ("{gone}:.x", "is not there"), ("{folder}:.x", "is not a file")])
def test_a_dry_run_refuses_the_copy_the_start_refuses(tmp_path, value, match):
    source = tmp_path / "src"
    source.write_text("x\n")
    value = value.format(src=source, gone=tmp_path / "gone", folder=tmp_path)
    with pytest.raises(ValueError, match=f"--copy .*{match}"):
        s.main(["codex", "--copy", value, "--dry-run"])


# F6 (low): --memory 100 (bytes), 1k or 5m passed: Podman refused it deep in the start ("minimum memory limit allowed
# is 6MB"), a Bubblewrap scope with MemoryMax=100 killed the agent at once.

# (launcher r3 H5: the floor is now 128m - below it the sandbox's supervisor itself was killed, live on the Mac)
@pytest.mark.parametrize("value", ["100", "1k", "5m", "64m", "131071k"])
def test_a_memory_limit_below_podmans_smallest_is_refused(value):
    with pytest.raises(ValueError, match="--memory is at least 128m"):
        s.resource_limits(s.parse_args(["codex", "--memory", value]))


def test_a_memory_limit_of_6m_and_more_is_taken():
    assert s.resource_limits(s.parse_args(["codex", "--memory", "128m"]))["memory"] == "128m"
    assert s.resource_limits(s.parse_args(["codex", "--memory", "131072k"]))["memory"] == "131072k"


def test_a_resume_whose_copied_file_is_gone_keeps_the_homes_copy(tmp_path, own_home, capsys):
    home = tmp_path / "kept-home"
    home.mkdir(mode=0o700)
    (home / ".npmrc").write_text("registry=kept\n")
    argv = ["codex", "--no-auth", "--copy", f"{tmp_path / 'gone'}:.npmrc", "--state-dir", str(home)]
    s.main([*argv, "--dry-run"])  # no "is not there": the HOME has it
    assert json.loads(capsys.readouterr().out)["copies"] == [f"{tmp_path / 'gone'}:.npmrc"]
    assert s.prepare_home(s.parse_args(argv), home) == []
    assert (home / ".npmrc").read_text() == "registry=kept\n"


# F7: --secret-env PATH=S (or HOME, CODEX_HOME ...) passed the dry run - --env PATH is refused there - and was refused
# only late in the start (secret_environment, read for the agent's environment). A secret that is not kept stays
# what the start offers to keep (late_fixes: asked), never a refusal of the dry run.

@pytest.fixture
def kept_secret(tmp_path, monkeypatch, own_home):
    monkeypatch.setenv("SANDBOX_AI_SECRETS", "file")
    monkeypatch.setenv("SANDBOX_AI_SECRETS_PLAIN", "1")
    s.load_secret_store_module().store().set("MYS", "value")


@pytest.mark.parametrize("name", ["PATH", "HOME", "CODEX_HOME"])
def test_a_dry_run_refuses_a_sandbox_owned_secret_env(kept_secret, name):
    with pytest.raises(ValueError, match=f"Sandbox-owned variable cannot be overridden: {name}"):
        s.main(["codex", "--secret-env", f"{name}=MYS", "--dry-run"])


def test_a_dry_run_takes_a_kept_secret_and_one_to_keep(kept_secret, capsys):
    s.main(["codex", "--secret-env", "TOKEN_A=MYS", "--secret-env", "NOPE", "--dry-run"])
    assert json.loads(capsys.readouterr().out)["secret_env"] == ["TOKEN_A=MYS", "NOPE"]


# F8: --state-dir of a folder made with mkdir (0755), or of a file, passed the dry run; the start refused it ("must
# be owned by you and have mode 0700", a file: "[Errno 17] File exists") once its session was made, with no way on.

def test_a_state_dir_that_is_not_private_is_refused_with_its_fix(tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o755)
    home.chmod(0o755)
    with pytest.raises(s.FIXES.Missing, match="--state-dir .* must be owned by you and have mode 0700 \\(it has 755\\)") as caught:
        s.main(["codex", "--state-dir", str(home), "--dry-run"])
    assert caught.value.fixes[0]["commands"] == [["chmod", "700", "--", str(home)]]


def test_a_state_dir_that_is_a_file_is_refused(tmp_path):
    (tmp_path / "file").write_text("x")
    with pytest.raises(ValueError, match="--state-dir .* is not a folder"):
        s.main(["codex", "--state-dir", str(tmp_path / "file"), "--dry-run"])


def test_a_private_or_new_state_dir_passes(tmp_path, capsys):
    (tmp_path / "home").mkdir(mode=0o700)
    for home in (tmp_path / "home", tmp_path / "new" / "home"):
        s.main(["codex", "--state-dir", str(home), "--dry-run"])
        capsys.readouterr()


# F9 (low): --log-dir of a file passed the dry run; the start ended "[Errno 17] File exists".

def test_a_log_dir_that_is_a_file_is_refused(tmp_path):
    (tmp_path / "file").write_text("x")
    with pytest.raises(ValueError, match="--log-dir .* is not a folder"):
        s.main(["codex", "--log-dir", str(tmp_path / "file"), "--dry-run"])


def test_a_mount_replaced_by_a_later_one_is_never_asked_for(tmp_path, capsys):
    mine = tmp_path / "mine"
    mine.mkdir()
    s.main(["codex", "--mount", f"{tmp_path / 'gone'}:/mnt/a:ro", "--mount", f"{mine}:/mnt/a:ro", "--dry-run"])
    assert json.loads(capsys.readouterr().out)["mounts"] == [f"{mine}:/mnt/a:ro"]
