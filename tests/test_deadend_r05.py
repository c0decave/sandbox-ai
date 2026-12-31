"""Dead-end round R05 of 0.2.90 (toolchains, kits, plugins, skills): every refusal of the area offers its way on and
does it in place - a toolchain whose libraries the agent's image lacks (the image extended and built), one the host
cannot run under Bubblewrap (Podman instead), a detach or remove that stood in the way, a kit change on a built-in
or missing kit, a plugin for a sandbox started without the plugin store."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_guard  # noqa: E402

home_guard.ensure()

import test_toolchains as tt  # noqa: E402
from test_toolchains import data_home, signing_key  # noqa: E402,F401  (fixtures)

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("agent_sandbox_deadend_r05", ROOT / "sandbox/agent_sandbox.py")
s = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(s)
T = s.load_toolchains_module()


@pytest.fixture
def needing(tmp_path, signing_key, data_home):
    """The toolchains gui (signed) that needs libXtst.so.6, which sandbox-ai's images do not have, and odd, whose
    library no host has."""
    key, trusted = signing_key
    entries = [tt.entry(tmp_path, name="gui", needs={"glibc": "2.17", "libraries": ["libXtst.so.6"]}),
               tt.entry(tmp_path, name="odd", needs={"glibc": "2.17", "libraries": ["libsandboxainone.so.1"]})]
    source = tt.catalog(tmp_path, entries, key)
    for name in ("gui", "odd"):
        T.add(name, source, out=lambda line: None, keys=trusted)
    return T.installed()


def parsed(*options):
    a = s.parse_args(["claude", *options])
    a.mode = "medium"
    return a


# --- toolchains: what the image or the host lacks ------------------------------------------------------------------


def test_a_library_the_agents_image_lacks_is_offered_as_its_extension_and_build(needing, monkeypatch):
    """Podman, sandbox-ai's own image: the library is not among OWN_IMAGE's - the way on is the image extended with
    the Debian package that brings it, then built (before: a refusal without any)."""
    monkeypatch.setattr(s, "toolchain_image_probe", lambda a: None)
    a = parsed("--toolchain", "gui", "--backend", "podman")
    with pytest.raises(s.FIXES.Missing) as caught:
        s.plan_toolchains(a)
    assert "libXtst.so.6" in str(caught.value)
    (item,) = caught.value.fixes
    assert item["verdict"] == "offered" and item["kind"] == "image"
    assert item["commands"] == [["sandbox-ai", "images", "extend", "claude", "--add-os", "libxtst6"],
                                ["sandbox-ai", "build", "claude"]]


def test_an_image_whose_extension_brings_the_library_starts_with_the_toolchain(needing, monkeypatch):
    """Once extended and built the image itself is looked at: what it has is no refusal any more."""
    seen = []
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)
    monkeypatch.setattr(s, "toolchain_image_lacks", lambda a, libraries: seen.append(list(libraries)) or [])
    a = parsed("--toolchain", "gui", "--backend", "podman")
    s.plan_toolchains(a)
    assert seen == [["libXtst.so.6"]] and [e["name"] for e in s.toolchain_entries(a)] == ["gui"]
    monkeypatch.setattr(s, "toolchain_image_lacks", lambda a, libraries: list(libraries))
    with pytest.raises(s.FIXES.Missing, match="libXtst.so.6"):
        s.plan_toolchains(parsed("--toolchain", "gui", "--backend", "podman"))


def test_the_image_probe_reads_the_loaders_cache_in_a_container_without_network():
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "libXtst.so.6\n", "")
    assert T.image_lacks(["podman"], "localhost/claude-sandbox:latest", ["libXtst.so.6", "libz.so.1"], run) == \
        ["libXtst.so.6"]
    assert "--network=none" in calls[0] and "--pull=never" in calls[0] and calls[0][-2:] == ["libXtst.so.6",
                                                                                              "libz.so.1"]
    failed = lambda argv, **kwargs: subprocess.CompletedProcess(argv, 125, "", "image not known")  # noqa: E731
    assert T.image_lacks(["podman"], "localhost/x:latest", ["libXtst.so.6"], failed) is None


@pytest.mark.parametrize("library, package", [("libXtst.so.6", "libxtst6"), ("libgtk-3.so.0", "libgtk-3-0"),
                                               ("libpng16.so.16", "libpng16-16"), ("libjpeg.so.62", "libjpeg62-turbo"),
                                               ("libnss3.so", "libnss3"), ("libfoo", None)])
def test_a_librarys_debian_package(library, package):
    assert T.debian_package(library) == package


def test_a_toolchain_this_host_cannot_run_under_bubblewrap_is_offered_with_podman(needing, monkeypatch):
    monkeypatch.setattr(s.shutil, "which", lambda name: "/usr/bin/podman" if name == "podman" else None)
    a = parsed("--toolchain", "odd", "--backend", "bwrap")
    with pytest.raises(s.FIXES.Missing) as caught:
        s.plan_toolchains(a)
    (item,) = caught.value.fixes
    assert item["options"] == {"add": ["--backend", "podman"], "remove": ["--backend"]} and \
        item["verdict"] == "offered"


def test_the_start_s_fix_plan_carries_the_images_extension(needing, monkeypatch, tmp_path, capsys):
    """Through the launcher (--fix-plan: what the app and the web ask with): the extension and the build."""
    monkeypatch.setattr(s, "toolchain_image_probe", lambda a: None)
    monkeypatch.setattr(s, "optional_fixes", lambda a: [])
    monkeypatch.setattr(s, "missing_ahead", lambda a, known=(), checked=None: [])
    (tmp_path / "w").mkdir()
    s.launch(["claude", "--backend", "podman", "--toolchain", "gui", "--workspace", str(tmp_path / "w"),
                   "--no-config", "--fix-plan"])
    out = capsys.readouterr().out
    plan = json.loads(out[out.index("{"):])
    item = next(item for item in plan["fixes"] if item["id"] == "image-libraries:claude")
    assert item["verdict"] == "offered" and item["commands"][0][:4] == ["sandbox-ai", "images", "extend", "claude"]


# --- toolchains: a live attach, a detach and a remove that stood in the way ----------------------------------------

from test_toolchains import Launcher, running  # noqa: E402,F401  (the fixture of a running sandbox)

t = tt.t  # (the toolchains module the fixture `running` works with)


def test_a_live_attach_whose_image_lacks_a_library_is_kept_for_the_restart_that_offers_the_image(running, tmp_path,
                                                                                                  signing_key):
    r = running
    key, trusted = signing_key
    t.add("gui", tt.catalog(tmp_path, [tt.entry(tmp_path, name="gui", needs={"glibc": "2.17",
                                                                              "libraries": ["libXtst.so.6"]})],
                            key, name="gui.json"), out=lambda line: None, keys=trusted)
    kept = []
    options = {**r.options, "keeper": lambda record, value, add=True: kept.append(value) or True}
    t.session_of, real = (lambda record: "claude-5"), t.session_of
    try:
        with pytest.raises(ValueError, match="runs an image without libXtst.so.6, which gui needs.*--toolchain gui is "
                                             "kept.*sandbox-ai resume claude-5 --restart") as caught:
            t.attach(r.record, "gui", probe=lambda libraries: list(libraries), **options)
        assert caught.value.restart == ["resume", "claude-5", "--restart"] and kept == ["gui"]
        # what the running container has (its image extended) is attached
        assert t.attach(r.record, "gui", probe=lambda libraries: [], **r.options) == ["gui"]
    finally:
        t.session_of = real


def answered(monkeypatch, answer):
    fixes = t.module("fixes")
    monkeypatch.setattr(fixes, "on_terminal", lambda: True)
    monkeypatch.setattr(fixes, "answer", lambda question, read=None: answered.asked.append(question) or answer)
    answered.asked = []
    return fixes


def live_main(monkeypatch, r):
    """toolchain's main as typed, against the fixture's running sandbox (its helper and processes faked)."""
    monkeypatch.setitem(t._modules, "net", type("Net", (), {"running": staticmethod(lambda: {"claude-1": r.record}),
                                                           "choose": staticmethod(lambda runs, run, command=None:
                                                                                  r.record)}))
    monkeypatch.setitem(t._modules, "devices", type("Devices", (), {"sandbox_processes": staticmethod(
        lambda record: {"user": 1, "mntns": {"mnt:[1]": 1}, "pids": [1]})}))
    monkeypatch.setattr(t, "run_helper", lambda *args, **kwargs: (0, ""))
    monkeypatch.setitem(t._modules, "intro", type("Intro", (), {"refreshed": staticmethod(lambda record, out: None)}))
    monkeypatch.setattr(t, "keep", lambda record, value, add=True: False)


def test_a_detach_of_what_others_require_detaches_them_first_after_one_question(running, monkeypatch):
    r = running
    t.attach(r.record, "rust", **r.options)
    live_main(monkeypatch, r)
    answered(monkeypatch, "n")
    assert t.main(["detach", "claude-1", "cc"]) == 1
    assert any("detach rust first, then cc" in question for question in answered.asked)
    assert [row["name"] for row in t.run_listing(r.record)] == ["cc", "rust"]
    answered(monkeypatch, "y")
    assert t.main(["detach", "claude-1", "cc"]) == 0
    assert t.run_listing(r.record) == []


def test_a_detach_of_a_toolchain_given_at_the_start_offers_the_restart_without_it(running, monkeypatch):
    r = running
    t.attach(r.record, "go", **r.options)
    with t.locked(r.record):
        entries = t.load(r.record)
        entries[0]["source"] = "start"
        t.save(r.record, entries)
    live_main(monkeypatch, r)
    session = {"options": ["--toolchain", "go", "--offline"]}
    monkeypatch.setitem(t._modules, "sessions", type("Sessions", (), {
        "session_lock": staticmethod(lambda name: __import__("contextlib").nullcontext()),
        "load": staticmethod(lambda name: session), "save": staticmethod(lambda name, data: session.update(data))}))
    monkeypatch.setattr(t, "session_of", lambda record: "claude-5")
    fixes = answered(monkeypatch, "y")
    ran = []
    monkeypatch.setattr(fixes, "run_one", lambda command, terminal=False: ran.append(command) or (0, []))
    assert t.main(["detach", "claude-1", "go"]) == 0
    assert session["options"] == ["--offline"] and ran == [["sandbox-ai", "resume", "claude-5", "--restart"]]


def test_a_remove_of_a_mounted_toolchain_detaches_it_there_after_one_question(running, monkeypatch):
    r = running
    t.attach(r.record, "go", **r.options)
    live_main(monkeypatch, r)
    answered(monkeypatch, "n")
    assert t.main(["remove", "go"]) == 1 and "go" in t.installed()
    answered(monkeypatch, "y")
    assert t.main(["remove", "go"]) == 0
    assert "go" not in t.installed() and t.run_listing(r.record) == []
    assert any("detach it from claude-1, then remove it" in question for question in answered.asked)


# --- the web interface: a detach of one given at the start ---------------------------------------------------------

from test_web import FAKE_DOM, FAST, logged_in, run_driver, w  # noqa: E402,F401  (the service's real routes)

NODE = pytest.mark.skipif(not __import__("shutil").which("node"), reason="needs node")


def test_the_web_detach_of_one_given_at_the_start_answers_with_its_restart(logged_in, tmp_path, monkeypatch):
    """The service turns the host's answer into the page's restart (restart-needed): its "Restart" sends the
    resume the host named - never the line to copy."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    said = ("sandbox-ai toolchain: go was given at the start of claude-1 and stays for this run; it is out of the "
            "session's options now: its next start is without it - restart it now with: sandbox-ai resume web "
            "--restart\n")
    logged_in.runner.answers[("toolchain", "detach")] = (1, "", said)
    status, out = logged_in("POST", "/api/hosts/ct1/toolchains/web/remove", {"toolchain": "go"})
    assert status == 409 and out["code"] == "restart-needed", out
    assert json.loads(out["params"]["restart"]) == ["resume", "web", "--restart"] and out["params"]["name"] == "web"
    assert "sandbox-ai resume" not in out["error"] and "given at the start" in out["error"], out
    logged_in.runner.answers[("toolchain", "detach")] = (1, "", "sandbox-ai toolchain: something else\n")
    status, out = logged_in("POST", "/api/hosts/ct1/toolchains/web/remove", {"toolchain": "go"})
    assert out.get("code") != "restart-needed", out


@NODE
def test_the_web_detach_of_what_others_require_detaches_them_first(tmp_path):
    held = [{"name": "cc", "version": "14", "source": "added", "commands": ["cc"]},
            {"name": "rust", "version": "1", "source": "added", "commands": ["cargo"]}]
    driver = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "logs"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  const gone = [];
  answer = (method, path, sent) => {
    if (path === "/api/hosts/ct1/toolchains/web" && method === "GET") return __HELD__;
    if (path === "/api/hosts/ct1/toolchains/web/remove") {
      const tc = JSON.parse(sent).toolchain;
      if (tc === "cc" && !gone.includes("rust")) return { __status: 502, __code: "command-failed", __params: { host: "ct1", command: "sandbox-ai toolchain", status: "1" },
        __error: "sandbox-ai toolchain on ct1: exit status 1: sandbox-ai toolchain: rust requires cc: detach it first" };
      gone.push(tc); return { output: "detached" };
    }
    if (method === "GET") return path.includes("/limits/") ? {} : [];
    return { output: "done" };
  };
  vm.runInContext('resourcesCard(__main, { name: "web", id: "web-1", host: "ct1", state: "running", kind: "session", directory: "/d", keep: true })', context);
  await settle();
  const card = document.getElementById("resources-card");
  const row = card.all().find(n => n.tagName === "tr" && n.children[0] && n.children[0].textContent === "cc");
  row.all().find(n => n.tagName === "button" && n.textContent === "Remove").fire("click"); await settle();
  const question = card.all().filter(n => n.className === "confirm").map(n => n.textContent).find(text => /requires cc/.test(text));
  button(card, "Yes, detach them").fire("click"); await settle(); await settle();
  console.log(JSON.stringify({ question, posts: posts(), gone }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__HELD__", json.dumps(held))
    result = run_driver(tmp_path, driver, "toolchains-needing")
    assert result["question"] == "rust requires cc. Detach rust first, then cc?"
    assert result["gone"] == ["rust", "cc"], result


def test_the_web_makes_a_copy_of_a_built_in_kit_with_from(logged_in, tmp_path, monkeypatch):
    """The Kits page's × of a built-in kit's part: the copy of yours first (kits new --from), then the removal."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    status, out = logged_in("POST", "/api/hosts/ct1/kits", {"name": "bh", "from": "bh", "agents": ["claude"]})
    assert status == 200, out
    assert logged_in.runner.calls[-1][1] == ["kits", "new", "--agent=claude", "--from", "bh", "--", "bh"]
    status, out = logged_in("POST", "/api/hosts/ct1/kits", {"name": "bh", "from": "../x"})
    assert status == 400, out


@NODE
def test_the_web_kits_page_removes_a_built_in_kits_part_from_a_copy_of_yours(tmp_path):
    kits = {"kits_dir": "/k", "kits": [{"name": "bh", "kind": "builtin", "editable": False,
                                        "agents": {"claude": {"skills": ["hunt"], "plugins": []}}}]}
    driver = FAKE_DOM + r"""
const posts = () => calls.filter(c => c.method !== "GET").map(c => [c.path, JSON.parse(c.body)]);
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c", terminals: true }; state.host = "ct1"; state.page = "kits"; state.hosts = [{ name: "ct1", kind: "ssh", ssh: "root@ct1", port: 22 }];', context);
  answer = (method, path) => method === "GET" ? (path.endsWith("/kits") ? __KITS__ : {}) : { output: "done" };
  vm.runInContext('pages.kits(__main)', context);
  await settle();
  const main = vm.runInContext('__main', context);
  main.all().find(n => n.tagName === "button" && n.textContent === "×").fire("click"); await settle();
  const question = main.all().filter(n => n.className === "confirm").map(n => n.textContent)[0];
  button(main, "Yes, remove it").fire("click"); await settle();
  console.log(JSON.stringify({ question, posts: posts() }));
})().catch(e => { console.error(e.stack); process.exit(1); });
""".replace("__KITS__", json.dumps(kits))
    result = run_driver(tmp_path, driver, "kits-copy")
    assert "a copy of yours on ct1 replaces it for claude" in result["question"]
    assert result["posts"][0] == ["/api/hosts/ct1/kits", {"name": "bh", "from": "bh", "agents": ["claude"]}]
    assert result["posts"][1][0] == "/api/hosts/ct1/kits/bh/remove-skill"


# --- a kit's needs: what it needs from the start, a fix of the plan ------------------------------------------------


def test_a_kits_api_key_the_start_does_not_give_is_a_fix_of_its_plan(tmp_path, monkeypatch, capsys):
    """kit elevenlabs needs --api-key api.elevenlabs.io=ELEVENLABS_API_KEY: the start's plan (the app's, the web's,
    --fix-only) offers the option, not only a note to type it (dead-end R05)."""
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(name, str(tmp_path / name))
    (tmp_path / "w").mkdir()
    a = parsed("--kit", "elevenlabs", "--workspace", str(tmp_path / "w"))
    (item,) = [item for item in s.kit_needs_fixes(a)]
    assert item["options"]["add"] == ["--api-key", "api.elevenlabs.io=ELEVENLABS_API_KEY"] and not item["needed"]
    given = parsed("--kit", "elevenlabs", "--workspace", str(tmp_path / "w"), "--api-key",
                   "api.elevenlabs.io=ELEVENLABS_API_KEY")
    assert s.kit_needs_fixes(given) == []
    assert any(i["id"] == item["id"] for i in s.optional_fixes(a))
