"""User 2026-12-26 (their 0.2.87): "die einträge bei verbindungen freigeben ... schwanken in ihrer position" - the web's
Approvals list as the app's: the rows of the tab in an order of their own, never in the order the hosts' lists came in.
The page kept each row where it first came: a question of a host read late, one that came back after its host's
list could not be read once (every answered row went and came again at the end), or the same questions after a
reload stood elsewhere. Open questions: the oldest on top, this machine's first, then the other hosts by name; the
answered tabs: the newest answer first - the same order as the app's (pages_01_helpers.listed_order)."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = { orders: [] };
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.page = "approvals"; state.host = "local";', context);
  const q = (host, run, id, time, extra) => Object.assign({ host, id, run, sandbox: run, kind: "connect",
    question: `connect to ${id}.example:443`, time, state: "open", seconds_left: 30, max_scope: "always" }, extra || {});
  const T = "2026-12-26T10:00:0";
  const allowed = (host, run, id, time, answered) => q(host, run, id, time, { state: "allowed", answered,
    result: { decision: "allow", scope: "once" } });
  let open = [], every = [], allFails = false;
  answer = (method, path) => {
    if (path.startsWith("/api/approvals/all")) return allFails ? new Error("host down") : { questions: every, errors: {} };
    if (path.startsWith("/api/approvals")) return { questions: open, errors: {} };
    return {};
  };
  const order = () => vm.runInContext("approvalsView.body", context).children
    .filter(r => !r.hidden).map(r => `${r.attributes["data-host"]} ${r.attributes["data-id"]}`);
  const draw = async () => { await vm.runInContext("pages.approvals(__main)", context); await settle(); result.orders.push(order()); };
  // 1: beta's question read first, this machine's later (the hosts' lists in another order)
  open = [q("beta", "rb", "1766743203-7-1", T + "3Z"), q("local", "ra", "1766743202-7-1", T + "2Z")];
  await draw();
  // 2: a host read late (alpha) with the oldest question, and one more of this machine asked in the same second as
  //    the first, with a higher id
  open = [q("alpha", "rc", "1766743201-7-1", T + "1Z"), ...open, q("local", "ra", "1766743202-7-10", T + "2Z")];
  await draw();
  // 3: the same questions, listed in another order
  open = [open[2], open[0], open[3], open[1]];
  await draw();
  // the Allowed tab: the newest answer first, whatever order the lists come in, also after a failed read
  open = [];
  every = [allowed("beta", "rb", "1766743201-7-1", T + "1Z", T + "5Z"), allowed("local", "ra", "1766743202-7-1", T + "2Z", T + "4Z"),
           allowed("local", "rz", "1766743203-7-1", T + "3Z", T + "6Z")];
  vm.runInContext('approvalsView.tab = "allowed";', context);
  await draw();
  allFails = true;
  await draw();
  allFails = false;
  every = [every[2], every[0], every[1]];
  await draw();
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_lists_the_questions_in_an_order_of_their_own(tmp_path):
    orders = run_driver(tmp_path, DRIVER, "approvals-order")["orders"]
    assert orders[0] == ["local 1766743202-7-1", "beta 1766743203-7-1"], "this machine's first"
    expected = ["local 1766743202-7-1", "local 1766743202-7-10", "alpha 1766743201-7-1", "beta 1766743203-7-1"]
    assert orders[1] == expected, "a host read late and a new question go where they belong, not at the end"
    assert orders[2] == expected, "the same questions in another order: the same rows"
    newest = ["local 1766743203-7-1", "beta 1766743201-7-1", "local 1766743202-7-1"]
    assert orders[3] == newest, "the newest answer first"
    assert orders[5] == newest, "after a read that failed and lists in another order: the same rows"
