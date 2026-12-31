"""Happy/sad/edge contracts for the functions that offer the ways on of the dead-end rounds (0.2.90)."""
import subprocess  # noqa: F401
from test_agent_sandbox_contracts import (  # noqa: F401
    isolated_host, one_claude_account, s, scenario,
)

IMAGE = "localhost/claude-sandbox:latest"


def started(*options):
    """A start of Claude Code with OPTIONS typed (launch() keeps them as typed_tokens)."""
    a = s.parse_args(["claude", *options])
    a.typed_tokens = ["claude", *options]
    return a


def by_id(fixes):
    return {item["id"]: item for item in fixes}


def test_typed_count(scenario):
    if scenario == "happy":
        a = started("--env", "A", "--env=B")
        assert s.typed_count(a, "--env") == 2
    elif scenario == "sad":  # not typed, and a start that keeps no typed tokens at all
        assert s.typed_count(started("--env", "A"), "--no-proxy") == 0
        assert s.typed_count(s.parse_args(["claude", "--no-proxy"]), "--no-proxy") == 0
    else:  # after "--" it is the agent's own word; a short form counts as its long one
        a = started()
        a.typed_tokens = ["claude", "-w", "/x", "--", "--workspace", "/y"]
        assert s.typed_count(a, "--workspace") == 1


def test_without_options_fix(scenario):
    if scenario == "happy":  # typed: taken out of the start's options - a flag as a flag, a value with its option
        a = started("--no-proxy", "--env", "A")
        item = s.without_options_fix(a, {"--no-proxy": None, "--env": 1}, "lacking", "q")
        assert item["verdict"] == "offered" and item["choice"] == "q"
        assert item["options"] == {"add": [], "remove": ["--env"], "flags": ["--no-proxy"]}
    elif scenario == "sad":  # one more of them than the refusal means: which one is yours to say
        a = started("--env", "A", "--env", "B")
        item = s.without_options_fix(a, {"--env": 1}, "lacking", "q")
        assert item["verdict"] == "manual" and item["options"] is None and "--env meant" in item["why"]
    else:  # from the project file: named, not offered
        a = started()
        a.project_document, a.project_config = {"options": ["--no-proxy"]}, "/w/sandbox.json"
        item = s.without_options_fix(a, {"--no-proxy": None}, "lacking", "q", title="go on")
        assert item["verdict"] == "manual" and item["title"] == "go on"
        assert "the project file /w/sandbox.json" in item["why"]


def test_option_ways(scenario):
    if scenario == "happy":  # the change, without the other option, without the option itself
        a = started("--no-proxy", "--probe")
        refusal = s.option_ways(a, "--probe does not go with --no-proxy; drop one", "--probe", ["--no-proxy"],
                                add={"add": ["--backend", "podman"], "remove": ["--backend"]}, title="use Podman")
        assert isinstance(refusal, s.FIXES.Missing) and str(refusal) == "--probe does not go with --no-proxy; drop one"
        assert [item["id"] for item in refusal.fixes] == [
            "option:backend-podman", "option:without---no-proxy", "option:without---probe"]
        assert all(item["verdict"] == "offered" and item["choice"] == "with:--probe" for item in refusal.fixes)
        assert refusal.fixes[0]["missing"] == "--probe does not go with --no-proxy"
    elif scenario == "sad":  # nothing to change to and nothing to drop: the refusal alone
        refusal = s.option_ways(started(), "no way", "", [])
        assert str(refusal) == "no way" and refusal.fixes == []
    else:  # a flag the change takes out that is not typed stays: that way is yours
        a = started()
        a.project_document = {"options": ["--gui-wayland"]}
        refusal = s.option_ways(a, "refused", "", [], add={"add": ["--gui"], "flags": ["--gui-wayland"]})
        (item,) = refusal.fixes
        assert item["verdict"] == "manual" and item["options"] is None
        assert "--gui-wayland out of the project file" in item["why"]


def test_proxy_ways(scenario):
    if scenario == "happy":
        refusal = s.proxy_ways(started("--probe", "--no-proxy"), "--probe needs the proxy", "--probe")
        assert set(by_id(refusal.fixes)) == {"option:without---no-proxy", "option:without---probe"}
        assert refusal.fixes[0]["missing"] == "--probe needs the connection proxy"
    elif scenario == "sad":  # neither --no-proxy nor --offline: only the way without the option
        refusal = s.proxy_ways(started("--probe"), "needs the proxy", "--probe")
        assert [item["id"] for item in refusal.fixes] == ["option:without---probe"]
    else:  # both switch the proxy off: each has its way
        refusal = s.proxy_ways(started("--probe", "--no-proxy", "--offline"), "needs the proxy", "--probe")
        assert [item["id"] for item in refusal.fixes] == [
            "option:without---no-proxy", "option:without---offline", "option:without---probe"]


def test_backend_ways(scenario, monkeypatch):
    if scenario == "happy":
        refusal = s.backend_ways(started("--probe", "--backend", "bwrap"), "--probe needs Podman", "--probe")
        found = by_id(refusal.fixes)
        assert found["option:backend-podman"]["options"] == {"add": ["--backend", "podman"], "remove": ["--backend"]}
        assert found["option:backend-podman"]["title"] == "start it with Podman"
        assert "option:without---probe" in found
    elif scenario == "sad":  # an option the start did not type: the way without it is yours
        refusal = s.backend_ways(started(), "needs Podman", "--probe")
        assert by_id(refusal.fixes)["option:without---probe"]["verdict"] == "manual"
    else:  # Bubblewrap is Linux only: elsewhere it is no way on
        monkeypatch.setattr(s.sys, "platform", "darwin")
        refusal = s.backend_ways(started("--probe"), "needs Bubblewrap", "--probe", backend="bwrap")
        assert [item["id"] for item in refusal.fixes] == ["option:without---probe"]
        monkeypatch.setattr(s.sys, "platform", "linux")
        refusal = s.backend_ways(started("--probe"), "needs Bubblewrap", "--probe", backend="bwrap")
        assert refusal.fixes[0]["id"] == "option:backend-bwrap"


def test_virtual_display_ways(scenario):
    if scenario == "happy":
        refusal = s.virtual_display_ways(started("--gui-wayland"), "no Wayland here")
        virtual, without = refusal.fixes
        assert virtual["id"] == "option:gui-virtual" and virtual["verdict"] == "offered"
        assert virtual["options"] == {"add": ["--gui"], "remove": [], "flags": ["--gui-wayland"]}
        assert without["id"] == "option:without---gui-wayland" and str(refusal) == "no Wayland here"
    elif scenario == "sad":  # not the start's own option: neither way is taken for you
        refusal = s.virtual_display_ways(started(), "no Wayland here")
        assert [item["verdict"] for item in refusal.fixes] == ["manual", "manual"]
    else:  # the project file's --gui-wayland: named, yours to take there
        a = started()
        a.project_document, a.project_config = {"options": ["--gui-wayland"]}, "/w/sandbox.json"
        refusal = s.virtual_display_ways(a, "no Wayland here")
        assert all("/w/sandbox.json" in item["why"] and item["options"] is None for item in refusal.fixes)


def test_unset_variable_ways(scenario):
    if scenario == "happy":
        secret, without = s.unset_variable_ways(started("--env", "TOKEN"), "TOKEN")
        assert secret["id"] == "option:secret-env-TOKEN" and secret["verdict"] == "offered"
        assert secret["options"] == {"add": ["--secret-env", "TOKEN"], "remove": ["--env"]}
        assert without["options"]["remove"] == ["--env"] and without["title"] == "start without --env TOKEN"
        assert secret["choice"] == without["choice"] == "env:TOKEN"
    elif scenario == "sad":  # more --env than this one: which to change is yours to say
        secret, without = s.unset_variable_ways(started("--env", "TOKEN", "--env", "OTHER"), "TOKEN")
        assert secret["verdict"] == without["verdict"] == "manual" and secret["options"] is None
        assert "secrets set TOKEN" in secret["why"]
    else:  # the project file's --env
        a = started()
        a.project_document = {"options": ["--env", "TOKEN"]}
        secret, without = s.unset_variable_ways(a, "TOKEN")
        assert secret["verdict"] == without["verdict"] == "manual"
        assert "take --env TOKEN out of the project file" in secret["why"]


def test_kit_needs_fixes(scenario):
    key = "api.elevenlabs.io=ELEVENLABS_API_KEY"
    if scenario == "happy":
        (item,) = s.kit_needs_fixes(s.parse_args(["claude", "--kit", "elevenlabs"]))
        assert item["id"] == "option:api-key:" + key and item["options"]["add"] == ["--api-key", key]
        assert item["verdict"] == "offered" and not item["needed"]
    elif scenario == "sad":  # no kit, or the key given: nothing to fix
        assert s.kit_needs_fixes(s.parse_args(["claude"])) == []
        assert s.kit_needs_fixes(s.parse_args(["claude", "--kit", "elevenlabs", "--api-key", key])) == []
    else:  # handed in as --secret-env of that variable counts too; a kit named twice is asked for once
        a = s.parse_args(["claude", "--kit", "elevenlabs", "--secret-env", "ELEVENLABS_API_KEY"])
        assert s.kit_needs_fixes(a) == []
        assert len(s.kit_needs_fixes(s.parse_args(["claude", "--kit", "elevenlabs", "--kit", "elevenlabs"]))) == 1


def test_toolchain_image_fixes(scenario):
    a = s.parse_args(["claude"])
    a.image = IMAGE
    if scenario == "happy":
        (item,) = s.toolchain_image_fixes(a, ["libXtst.so.6", "libgtk-3.so.0"])
        assert item["id"] == "image-libraries:claude" and item["verdict"] == "offered" and item["network"]
        assert item["commands"] == [["sandbox-ai", "images", "extend", "claude", "--add-os", "libxtst6",
                                     "--add-os", "libgtk-3-0"], ["sandbox-ai", "build", "claude"]]
    elif scenario == "sad":  # a library no package is known for, or an image that is pulled rather than built
        assert s.toolchain_image_fixes(a, ["libXtst.so.6", "libfoo"]) == []
        a.image = "docker.io/library/debian:bookworm"
        assert s.toolchain_image_fixes(a, ["libXtst.so.6"]) == []
    else:  # nothing lacking; two libraries of one package name it once
        assert s.toolchain_image_fixes(a, []) == []
        (item,) = s.toolchain_image_fixes(a, ["libnss3.so", "libsmime3.so"])
        assert item["commands"][0][4:] == ["--add-os", "libnss3"]


def test_toolchain_image_lacks(scenario, monkeypatch):
    calls = []
    real = s.load_toolchains_module()
    code, out = {"happy": (0, "libXtst.so.6\n"), "sad": (125, ""), "edge": (0, "")}[scenario]

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, code, out, "")

    class Toolchains:  # (the real check, its podman run replaced)
        def image_lacks(self, podman, image, libraries):
            return real.image_lacks(podman, image, libraries, run=run)

    monkeypatch.setattr(s, "load_toolchains_module", Toolchains)
    a = s.parse_args(["claude"])
    a.image = IMAGE
    if scenario == "happy":
        assert s.toolchain_image_lacks(a, ["libXtst.so.6", "libz.so.1"]) == ["libXtst.so.6"]
        assert calls[0][0] == "podman" and IMAGE in calls[0] and "--network=none" in calls[0]
    elif scenario == "sad":  # the image cannot be looked at
        assert s.toolchain_image_lacks(a, ["libXtst.so.6"]) is None
    else:  # nothing to look for: no container at all
        assert s.toolchain_image_lacks(a, []) == [] and calls == []


def test_toolchain_image_probe(scenario, monkeypatch):
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)
    seen = []
    monkeypatch.setattr(s, "toolchain_image_lacks", lambda a, libraries: seen.append(libraries) or ["libz.so.1"])
    a = s.parse_args(["claude", "--backend", "podman"])
    a.image = IMAGE
    if scenario == "happy":
        probe = s.toolchain_image_probe(a)
        assert seen == []  # (looked at only when asked)
        assert probe(["libz.so.1"]) == ["libz.so.1"] and seen == [["libz.so.1"]]
    elif scenario == "sad":  # no Podman here, or another backend: nothing is looked at
        monkeypatch.setattr(s.shutil, "which", lambda name: None)
        assert s.toolchain_image_probe(a) is None
        monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/" + name)
        a.backend = "bwrap"
        assert s.toolchain_image_probe(a) is None
    else:  # an image of your own, or a --probe start
        a.image = "docker.io/library/debian:bookworm"
        assert s.toolchain_image_probe(a) is None
        a.image, a.probe = IMAGE, True
        assert s.toolchain_image_probe(a) is None


def test_workspace_root_fix(scenario, monkeypatch):
    import grp
    import pwd
    monkeypatch.setattr(s.os, "geteuid", lambda: 1234)
    monkeypatch.setattr(s.os, "getegid", lambda: 5678)
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: ("alice",))
    monkeypatch.setattr(grp, "getgrgid", lambda gid: ("staff",))
    if scenario == "happy":
        item = s.workspace_root_fix("/srv/projects/app", "/srv")
        assert item["id"] == "folder:/srv/projects/app" and item["verdict"] == "manual"
        assert item["commands"] == [["sudo", "install", "-d", "-o", "alice", "-g", "staff", "/srv/projects/app"]]
        assert item["why"] == s.FIXES.ROOT_WHY and "/srv is not writable" in item["missing"]
    elif scenario == "sad":  # a user and a group without a name: their numbers
        def unknown(number):
            raise KeyError(number)
        monkeypatch.setattr(pwd, "getpwuid", unknown)
        monkeypatch.setattr(grp, "getgrgid", unknown)
        assert s.workspace_root_fix("/srv/app", "/srv")["commands"][0][3:7] == ["-o", "1234", "-g", "5678"]
    else:  # a name with a control character: the command keeps it, the words do not print it raw
        item = s.workspace_root_fix("/srv/a\x1bb", "/srv")
        assert item["commands"][0][-1] == "/srv/a\x1bb" and "\x1b" not in item["missing"]


def test_ssh_key_ways(scenario):
    """A key of mode proxy or agent in a start that cannot have it: the ways on, one question (dead-end round R13)."""
    import pytest
    if scenario == "happy":  # --offline: online, or without the key
        a = started("--ssh-key", "k1", "--offline")
        a.ssh_proxy_key_names, a.ssh_agent_names = [], ["k1"]
        with pytest.raises(s.FIXES.Missing) as refused:
            s.ssh_key_ways(a)
        ways = by_id(refused.value.fixes)
        assert set(ways) == {"option:without---offline", "option:without---ssh-key"}
        assert all(item["verdict"] == "offered" for item in ways.values())
    elif scenario == "sad":  # a proxy's key with Bubblewrap: with Podman, or without the key
        a = started("--ssh-key", "k1", "--backend", "bwrap")
        a.ssh_proxy_key_names, a.ssh_agent_names = ["k1"], []
        with pytest.raises(s.FIXES.Missing, match="Bubblewrap has no pod") as refused:
            s.ssh_key_ways(a)
        assert set(by_id(refused.value.fixes)) == {"option:backend-podman", "option:without---ssh-key"}
    else:  # a key of mode mcp only, or none: nothing to say; a proxy's with --podman-url: without it, or the key
        a = started("--ssh-key", "k1")
        a.ssh_proxy_key_names, a.ssh_agent_names = [], []
        assert s.ssh_key_ways(a) is None
        a = started("--ssh-key", "k1", "--podman-url", "unix:///run/x.sock")
        a.ssh_proxy_key_names, a.ssh_agent_names = ["k1"], []
        with pytest.raises(s.FIXES.Missing) as refused:
            s.ssh_key_ways(a)
        assert set(by_id(refused.value.fixes)) == {"option:without---podman-url", "option:without---ssh-key"}
