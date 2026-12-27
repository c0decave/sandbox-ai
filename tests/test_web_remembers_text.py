"""Review 2026-12-21 r3 L6 (web): what Allow always keeps was the host's English sentence ("always") in a de/pl/fi
page. The page says it from the list's fields ("remembers") in its own language; an older host's sentence as before."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
const rows = () => body.all().filter(n => n.attributes["data-id"]);
const row = (id) => rows().find(r => r.attributes["data-id"] === id);
const always = (r) => r.all().find(n => n.tagName === "button" && n.attributes["data-scope"] === "always").attributes.title;
(async () => {
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  vm.runInContext('setLanguage("de")', context);
  const q = (id, extra) => Object.assign({ host: "local", id, run: "r1", sandbox: "web", kind: "connect", question: `connect to ${id}`, seconds_left: 40, max_scope: "always", state: "open", always: "Allow always: English words" }, extra);
  const open = [q("1-1", { remembers: { tcp: "192.0.2.7:443", host: "api.example.org", verified: "certificate" } }),
                q("1-2", { remembers: { tcp: "192.0.2.7:443" } }), q("1-3")];
  answer = (method, path) => method === "GET" && path.startsWith("/api/approvals") ? { questions: open, errors: {} } : {};
  await vm.runInContext("pages.approvals(__main)", context); await settle();
  console.log(JSON.stringify({ named: always(row("1-1")), address: always(row("1-2")), older: always(row("1-3")) }));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_what_allow_always_keeps_is_said_in_the_pages_language(tmp_path):
    result = run_driver(tmp_path, DRIVER, "remembers-text")
    assert "api.example.org (durch sein Zertifikat bestätigt)" in result["named"], result
    assert "English words" not in result["named"] and "English words" not in result["address"]
    assert "192.0.2.7:443 (nur die Adresse)" in result["address"], result
    assert "English words" in result["older"], "an older host: its sentence"
