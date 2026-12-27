"""The page's side of files and prompts on a host (0.2.87; audit r3 W4 rest and R11 rest): a session's archive chosen
on this computer is imported on the chosen host, an export is saved to this computer, a start's workspace is looked
through with a file down, a file up (Replace when it is there) and Take ownership, and the host's prompt library is
listed, shown, saved (Replace when the name is kept) and deleted. A refusal carries the button that goes on."""
import json
import shutil

import pytest

from test_web import FAKE_DOM, logged_in, run_driver, w  # noqa: F401

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
ROWS = [{"name": "careful", "kind": "instructions", "description": "slow and sure", "replace": False, "builtin": True},
        {"name": "mine", "kind": "task", "description": "", "replace": False, "builtin": False}]


@pytest.fixture
def host(logged_in):
    hosts = w.module("hosts")
    hosts.save({"ct1": hosts.check("ct1", {"ssh": "root@192.0.2.10"})})
    return logged_in


def ran(call):
    return [c for c in call.runner.calls if c[1][:1] == ["prompts"]]


@pytest.mark.parametrize("name", ["local", "ct1"])
def test_the_prompts_of_that_host_are_listed_and_one_is_shown(host, name):
    host.runner.answers[("prompts", "list")] = (0, json.dumps(ROWS), "")
    host.runner.answers[("prompts", "show")] = (0, json.dumps({**ROWS[1], "text": "do it"}), "")
    assert host("GET", f"/api/hosts/{name}/prompts") == (200, ROWS)
    status, out = host("POST", f"/api/hosts/{name}/prompts/show", {"name": "mine"})
    assert status == 200 and out["text"] == "do it", out
    assert ran(host) == [(name, ["prompts", "list", "--json"]), (name, ["prompts", "show", "mine", "--json"])]
    for bad in ("", "-x", "a/b", "a\nb", " a", "x" * 61, 7, None):
        status, out = host("POST", f"/api/hosts/{name}/prompts/show", {"name": bad})
        assert status == 400 and out["code"] == "bad-name", (bad, out)
    assert len(ran(host)) == 2


def test_a_prompt_is_saved_with_its_text_on_standard_input_never_as_an_argument(host):
    host.runner.answers[("prompts", "save")] = (0, "kept\n", "")
    body = {"name": "mine", "kind": "instructions", "description": "my way", "replace": True, "text": "--force\nbe kind"}
    status, out = host("POST", "/api/hosts/ct1/prompts", body)
    assert status == 200, out
    assert ran(host) == [("ct1", ["prompts", "save", "mine", "--kind", "instructions", "--description=my way",
                                  "--replaces-builtin", "--file", "-"])]
    assert host.runner.inputs[-1] == "--force\nbe kind"
    for bad in ({"kind": "other"}, {"text": ""}, {"text": 5}, {"description": "a\nb"}, {"name": "--x"},
                {"text": "x" * (w.PROMPT_TEXT_LIMIT + 1)}):
        status, out = host("POST", "/api/hosts/ct1/prompts", {**body, **bad})
        assert status == 400, (bad, out)
    assert len(ran(host)) == 1


def test_a_kept_name_is_a_refusal_the_page_can_answer_and_replacing_is_asked_first(host):
    host.runner.answers[("prompts", "save")] = (2, "", "sandbox-ai prompts: mine is kept already (--force replaces it)\n")
    body = {"name": "mine", "kind": "task", "text": "go"}
    status, out = host("POST", "/api/hosts/ct1/prompts", body)
    assert status == 409 and out["code"] == "prompt-there" and out["params"] == {"host": "ct1", "name": "mine"}, out
    assert ran(host)[-1][1] == ["prompts", "save", "mine", "--kind", "task", "--appends", "--file", "-"]
    status, out = host("POST", "/api/hosts/ct1/prompts", {**body, "force": True})
    assert status == 400 and out["confirm"] == "prompt-replace" and len(ran(host)) == 1, out
    host.runner.answers[("prompts", "save")] = (0, "", "")
    status, out = host("POST", "/api/hosts/ct1/prompts", {**body, "force": True, "confirm": True})
    assert status == 200 and ran(host)[-1][1][-3:] == ["--force", "--file", "-"], out
    # another failure stays the command's own words
    host.runner.answers[("prompts", "save")] = (2, "", "sandbox-ai prompts: the library cannot be written\n")
    status, out = host("POST", "/api/hosts/ct1/prompts", body)
    assert status == 502 and out.get("code") != "prompt-there" and "cannot be written" in out["error"], out


def test_a_prompt_is_deleted_only_after_the_question(host):
    host.runner.answers[("prompts", "delete")] = (0, "", "")
    status, out = host("POST", "/api/hosts/ct1/prompts/delete", {"name": "mine"})
    assert status == 400 and out["confirm"] == "prompt-delete" and ran(host) == [], out
    status, out = host("POST", "/api/hosts/ct1/prompts/delete", {"name": "mine", "confirm": True})
    assert status == 200 and ran(host) == [("ct1", ["prompts", "delete", "mine"])], out


# -- the page ----------------------------------------------------------------------------------------------------

PREAMBLE = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "ct1"; state.hosts = [{ name: "local", kind: "local" }, { name: "ct1", kind: "ssh" }];', context);
  const sent = [], saved = [];
  Node.prototype.click = function () { if (this.tagName === "a") saved.push([this.attributes.href, this.attributes.download]); else this.fire("click"); };
  const main = vm.runInContext('el("div", {})', context);
  document.body.append(main);
  context.__main = main;
  const buttons = () => main.all().filter(n => n.tagName === "button" && !n.hidden).map(n => n.textContent);
  const click = async (label, nth) => { const found = main.all().filter(n => n.tagName === "button" && n.textContent === label && !n.hidden); const b = found[nth || 0]; if (!b) throw new Error("no " + label + ": " + buttons().join(" | ")); b.fire("click"); await settle(); };
  const parsed = (body) => (typeof body === "string" ? JSON.parse(body || "{}") : body && body.name ? { __file: body.name } : {});
"""
END = r"""
  result.sent = sent; result.saved = saved;
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""

FILES_DRIVER = PREAMBLE + r"""
  let room = { limit: 1000, free: 500, kept_seconds: 1800 }, there = true, uploads = 0, gone = __GONE__;
  answer = (method, path, body) => {
    const b = parsed(body);
    if (path === "/api/uploads" && method === "GET") return room;
    sent.push([method, path.replace("/api/hosts/", ""), b]);
    if (path === "/api/uploads") { uploads += 1; return { upload: "u" + uploads, bytes: 5 }; }
    if (path.endsWith("/folder-list")) return b.at === "src" ? { path: "src", entries: [{ name: "a b.txt", kind: "file", size: 2048 }], more: false }
      : { path: "", entries: [{ name: "src", kind: "dir", size: null }, { name: "notes.md", kind: "file", size: 10 }, { name: "l", kind: "link", size: null }], more: true };
    if (path.includes("/folder-file")) return path.includes("notes") ? { __status: 502, __error: "ssh: connect to host timed out", __code: "host-unreachable", __params: { host: "ct1" } } : { download: "d".repeat(32), name: "a b.txt" };
    if (path.endsWith("/folder-put")) {
      if (gone) { gone = false; return { __status: 404, __error: "gone", __code: "upload-gone" }; }
      if (there && !b.replace) return { __status: 409, __error: "notes.md is in /home/u/proj already", __code: "file-there", __params: { host: "ct1", name: b.name, root: "/home/u/proj" } };
      return { path: b.name, bytes: 5 };
    }
    if (path.endsWith("/folder-own")) return { changed: 3, skipped: [["src/x", "a mount point"]], problems: [] };
    return { __status: 404 };
  };
  vm.runInContext('filesCard(__main, { name: "web", host: "ct1", state: "stopped", keep: true, workspace: "/home/u/proj" })', context); await settle();
  const card = document.getElementById("files-card");
  result.first = card.textContent;
  // a file that does not come: the refusal with Try again, nothing handed to the browser
  await click("Download");
  result.refused = document.getElementById("files-card-said").textContent;
  result.refusedButtons = document.getElementById("files-card-said").all().filter(n => n.tagName === "button").map(n => n.textContent);
  result.savedAfterRefusal = saved.length;
  // into a folder, its file down
  await click("src/");
  result.where = document.getElementById("files-card-where").textContent;
  await click("Download");
  await click("Take ownership");
  result.owned = document.getElementById("files-card-said").textContent;
  document.getElementById("files-card-up").fire("click"); await settle();
  // a file of this computer: too large is said before anything is sent
  const file = document.getElementById("files-card-file");
  file.files = [{ name: "big.bin", size: 2000 }];
  await click("Upload here");
  result.tooLarge = document.getElementById("files-card-said").textContent;
  file.files = [{ name: "mid.bin", size: 800 }];
  await click("Upload here");
  result.noRoom = document.getElementById("files-card-said").textContent;
  result.sentBeforeUpload = sent.filter(x => x[0] === "PUT").length;
  // one that is there already: Replace, with the same upload
  file.files = [{ name: "notes.md", size: 5 }];
  await click("Upload here");
  result.there = document.getElementById("files-card-said").textContent;
  await click("Replace notes.md");
  result.after = document.getElementById("files-card-said").textContent;
""" + END

IMPORT_DRIVER = PREAMBLE + r"""
  let gone = true;
  answer = (method, path, body) => {
    const b = parsed(body);
    if (path === "/api/uploads" && method === "GET") return { limit: 1000, free: 1000 };
    sent.push([method, path.replace("/api/hosts/", ""), b]);
    if (path === "/api/uploads") return { upload: "u" + sent.filter(x => x[0] === "PUT").length, bytes: 9 };
    if (path.endsWith("/session-import")) {
      if (gone) { gone = false; return { __status: 404, __error: "gone", __code: "upload-gone" }; }
      return { name: "web", asked: [], approvals: [], manifest_sha256: "ab".repeat(32) };
    }
    return {};
  };
  vm.runInContext('sessionImportCard', context)(main, "ct1");
  document.getElementById("session-import-maps").value = ""; document.getElementById("session-import-as").value = "";
  document.getElementById("session-import-path").value = "";
  document.getElementById("session-import-file").files = [{ name: "web.tar.gz", size: 9 }];
  await click("Check");
  result.checked = main.textContent;
  await click("Import"); await click("Yes, import it");
  await click("Close");
""" + END

EXPORT_DRIVER = PREAMBLE + r"""
  let fails = true;
  answer = (method, path, body) => {
    if (path.includes("/session-archive")) { sent.push([method, path.replace("/api/hosts/", "")]); if (fails) { fails = false; return { __status: 409, __error: "web is stopped", __code: "start-stopped", __params: { host: "ct1", name: "web" } }; } return { download: "d".repeat(32), name: "web.tar.gz" }; }
    if (path.endsWith("/resume")) { sent.push([method, path.replace("/api/hosts/", "")]); return { output: "" }; }
    return { files: [], host: "ct1", name: "web" };
  };
  context.__s = { name: "web", host: "ct1", state: "stopped", kind: "session", keep: true };
  vm.runInContext('inspectCard(__main, __s, "files")', context); await settle();
  document.getElementById("session-files-card-workspace").checked = true;
  await click("Download…");
  result.question = main.textContent.includes("Download the folder of web on ct1");
  result.before = sent.length;
  await click("Yes, download");
  result.refused = main.textContent.includes("web on ct1 is stopped.");
  result.offers = buttons().filter(x => x.startsWith("Resume"));
  result.savedAfterRefusal = saved.length;
""" + END

PROMPTS_DRIVER = PREAMBLE + r"""
  let kept = true;
  answer = (method, path, body) => {
    const b = parsed(body);
    if (method !== "GET") sent.push([path.replace("/api/hosts/", ""), b]);
    if (path.endsWith("/prompts") && method === "GET") return __ROWS__;
    if (path.endsWith("/prompts/show")) return b.name === "careful" ? { name: "careful", kind: "instructions", description: "slow and sure", replace: true, builtin: true, text: "<b>go slow</b>" } : { name: "mine", kind: "task", description: "", replace: false, builtin: false, text: "do it" };
    if (path.endsWith("/prompts")) return kept && !b.force ? { __status: 409, __error: "a prompt mine is kept on ct1 already", __code: "prompt-there", __params: { host: "ct1", name: b.name } } : { output: "" };
    if (path.endsWith("/prompts/delete")) return { output: "" };
    return { __status: 404 };
  };
  await vm.runInContext('pages.prompts(__main)', context); await settle();
  result.first = main.textContent;
  await click("Show");
  result.shown = [document.getElementById("prompt-name").value, document.getElementById("prompt-kind").value, document.getElementById("prompt-replaces").checked, document.getElementById("prompt-text").value];
  result.builtin = document.getElementById("prompt-said").textContent;
  document.getElementById("prompt-name").value = "bad/name";
  await click("Save");
  result.badSent = sent.filter(x => x[0] === "ct1/prompts").length;
  document.getElementById("prompt-name").value = "mine"; document.getElementById("prompt-description").value = " my way ";
  await click("Save");
  result.there = document.getElementById("prompt-said").textContent;
  await click("Replace mine");
  await click("Delete");
  result.question = main.textContent.includes("Delete the prompt mine on ct1?");
  await click("Yes, delete it");
""" + END


@NODE
def test_a_workspaces_files_go_down_and_up_and_become_yours_again_on_the_chosen_host(tmp_path):
    result = run_driver(tmp_path, FILES_DRIVER.replace("__GONE__", "false"), "files")
    first = result["first"]
    assert "Workspace files of web on ct1" in first and "/home/u/proj" in first and "src/" in first, first
    assert "notes.md10 B" in first and "More than is shown here." in first, first
    assert "Could not download notes.md from ct1" in result["refused"] and result["refusedButtons"] == ["Try again"]
    assert result["savedAfterRefusal"] == 0 and result["where"] == "/home/u/proj/src", result
    file_url = "/api/hosts/ct1/folder-file?root=%2Fhome%2Fu%2Fproj&name=src%2Fa%20b.txt&prepare=1"
    # (the browser fetches the prepared download by its id: the command ran once)
    assert result["saved"] == [["/api/downloads/" + "d" * 32, "a b.txt"]], result["saved"]
    assert "Not changed: src/x (a mount point)" in result["owned"], result
    assert "The file is too large: 2.0 KiB, an upload takes 1000 B at most." in result["tooLarge"], result
    assert "The service's disk has room for 500 B, the file has 800 B." in result["noRoom"], result
    assert result["sentBeforeUpload"] == 0
    assert "notes.md is in /home/u/proj on ct1 already." in result["there"] and result["after"] == "", result
    root = {"root": "/home/u/proj"}
    assert result["sent"] == [
        ["POST", "ct1/folder-list", root], ["GET", "ct1/folder-file?root=%2Fhome%2Fu%2Fproj&name=notes.md&prepare=1", {}],
        ["POST", "ct1/folder-list", {**root, "at": "src"}], ["GET", file_url.replace("/api/hosts/", ""), {}],
        ["POST", "ct1/folder-own", {**root, "names": ["src/a b.txt"]}], ["POST", "ct1/folder-list", root],
        ["PUT", "/api/uploads", {"__file": "notes.md"}],
        ["POST", "ct1/folder-put", {**root, "name": "notes.md", "upload": "u1"}],
        ["POST", "ct1/folder-put", {**root, "name": "notes.md", "upload": "u1", "replace": True, "confirm": True}],
        ["POST", "ct1/folder-list", root]], result["sent"]


@NODE
def test_an_upload_the_service_dropped_meanwhile_is_sent_again_by_itself(tmp_path):
    result = run_driver(tmp_path, FILES_DRIVER.replace("__GONE__", "true"), "files-gone")
    puts = [item for item in result["sent"] if item[0] == "PUT" or item[1].endswith("folder-put")]
    assert [item[2].get("upload") for item in puts] == [None, "u1", None, "u2", "u2"], puts


@NODE
def test_an_archive_of_this_computer_is_imported_on_the_chosen_host(tmp_path):
    result = run_driver(tmp_path, IMPORT_DRIVER, "import")
    sent = result["sent"]
    assert [item[1] for item in sent] == ["/api/uploads", "ct1/session-import", "/api/uploads", "ct1/session-import",
                                          "ct1/session-import"], sent
    check, done = sent[3][2], sent[4][2]
    assert check["upload"] == "u2" and "path" not in check and check["check"] is True, check
    assert done["upload"] == "u2" and done["check"] is False and done["confirm"] is True, done
    assert done["checked"] == "ab" * 32  # (only the archive the check looked at)


@NODE
def test_an_export_is_saved_to_this_computer_after_the_question_and_a_refusal_keeps_its_fix(tmp_path):
    result = run_driver(tmp_path, EXPORT_DRIVER, "export")
    assert result["question"] and result["before"] == 0, result
    assert result["refused"] and result["savedAfterRefusal"] == 0, result
    assert result["offers"] == ["Resume web and go on"], result
    assert result["sent"][0] == ["GET", "ct1/starts/web/session-archive?confirm=1&with_workspace=1&prepare=1"], result["sent"]


@NODE
def test_the_prompts_page_shows_saves_replaces_and_deletes_on_the_chosen_host(tmp_path):
    result = run_driver(tmp_path, PROMPTS_DRIVER.replace("__ROWS__", json.dumps(ROWS)), "prompts")
    first = result["first"]
    assert "Prompts on ct1" in first and "carefulinstructionsbuilt inslow and sure" in first, first
    assert "minefirst promptyours" in first, first
    assert result["shown"] == ["careful", "instructions", True, "<b>go slow</b>"], result
    assert "careful is built in" in result["builtin"] and result["badSent"] == 0, result
    assert "ct1 keeps a prompt mine already." in result["there"] and result["question"], result
    body = {"name": "mine", "kind": "instructions", "description": "my way", "replace": True, "text": "<b>go slow</b>"}
    assert result["sent"] == [["ct1/prompts/show", {"name": "careful"}], ["ct1/prompts", body],
                              ["ct1/prompts", {**body, "force": True, "confirm": True}],
                              ["ct1/prompts/delete", {"name": "mine", "confirm": True}]], result["sent"]
