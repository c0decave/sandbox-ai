"""The web interface's confirmations of a cloud's metadata service the human opens (the user's decision, 2026-12-28:
"the human decides", the same rules for agent and MCP server): an MCP server's Release a target… of a network that
holds one (or of the address in another notation) and a sandbox's network card (Allow… of --allow-net / IP:PORT) say
that it hands this host's cloud credentials over - before the yes."""
import shutil

import pytest

from test_web import FAKE_DOM, run_driver

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  vm.runInContext('state.me = { user: "admin", csrf: "c" }; state.host = "local";', context);
  vm.runInContext("globalThis.__asked = []; confirmIn = (where, text) => { __asked.push(text); };", context);
  result.held = vm.runInContext(`[metadataHeld("169.254.0.0/16"), metadataHeld("::ffff:169.254.0.0/112"),
    metadataHeld("fd00::/8"), metadataHeld("10.0.0.0/8"), metadataHeld("128.0.0.0/1"), metadataHeld("nonsense"),
    metadataHeld("::/1"), metadataHeld("169.254.169.254")]`, context);
  result.targets = vm.runInContext(`["169.254.169.254:80", "[fd00:ec2::254]:80", "[::ffff:169.254.169.254]:80",
    "[::ffff:a9fe:a9fe]:80", "10.0.0.7:80", "169.254.169.254"].map(mcpMetadataTarget)`, context);
  // Release a target… of an MCP server
  const [open, form] = vm.runInContext('mcpReleaseForm({ name: "tf", status: "running" }, "local", null)', context);
  const fields = form.all();
  const kind = fields.find(n => n.tagName === "select"), value = fields.find(n => n.tagName === "input" && n.id === "mcp-allow-tf-value");
  const go = fields.find(n => n.tagName === "button");
  result.mcp = [];
  for (const [k, v] of [["network", "169.254.0.0/16"], ["network", "10.0.0.0/8"], ["tcp", "[::ffff:169.254.169.254]:80"]]) {
    kind.value = k; value.value = v;
    vm.runInContext("__asked.length = 0", context);
    go.fire("click");
    result.mcp.push(vm.runInContext("__asked.slice()", context));
  }
  // the network card of a sandbox
  answer = (method, path) => method === "GET" ? { allowed: {}, blocked: [], run: "r" } : { output: "" };
  result.card = [];
  for (const [id, v] of [["net-allow", "169.254.0.0/16 10.0.0.0/8"], ["net-tcp", "169.254.169.254:80"], ["net-allow", "10.0.0.0/8"]]) {
    main.children = [];
    vm.runInContext('networkCard(__main, { host: "local", name: "r" }, {})', context);
    await settle();
    const field = main.all().find(n => n.id === id);
    field.value = v;
    vm.runInContext("__asked.length = 0", context);
    const allow = main.all().find(n => n.tagName === "button" && n.textContent.startsWith("Allow"));
    allow.fire("click");
    await settle();
    result.card.push(vm.runInContext("__asked.slice()", context));
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_the_web_says_what_a_metadata_service_hands_over(tmp_path):
    result = run_driver(tmp_path, DRIVER, "metadata-warning")
    assert result["held"] == [["169.254.169.254", "169.254.170.2", "169.254.170.23"], ["169.254.169.254", "169.254.170.2",
                              "169.254.170.23"], ["fd00:ec2::254", "fd00:ec2::23"], [], ["169.254.169.254",
                              "169.254.170.2", "169.254.170.23"], [], [], ["169.254.169.254"]], result["held"]
    assert result["targets"] == [True, True, True, True, False, False], result["targets"]
    network, plain, mapped = result["mcp"]
    assert len(network) == 1 and "169.254.0.0/16 holds a cloud's metadata service" in network[0] \
        and "cloud credentials" in network[0], network
    assert len(plain) == 1 and "metadata" not in plain[0], plain
    assert len(mapped) == 1 and "is a cloud's metadata service" in mapped[0], mapped
    ranged, tcp, none = result["card"]
    assert len(ranged) == 1 and "169.254.0.0/16 holds a cloud's metadata service" in ranged[0] \
        and "cloud credentials" in ranged[0] and "10.0.0.0/8 holds" not in ranged[0], ranged
    assert len(tcp) == 1 and "169.254.169.254:80 is a cloud's metadata service" in tcp[0], tcp
    assert len(none) == 1 and "metadata" not in none[0], none
