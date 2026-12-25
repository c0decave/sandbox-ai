"""The web interface says a connection, a lookup and a name question in the page's language (the user 2026-12-24:
the German app said them in German, the web page in the host's English - the live questions and the history): from
the fields the host lists with each question (destination, protocol, the name the agent sent, the name looked up or
used), as the desktop app does; a question without them (another kind, an older host) is shown as the host says it."""
import json
import shutil
import subprocess

import pytest

from test_web import FAKE_DOM, WEB

DRIVER = FAKE_DOM + r"""
(async () => {
  const result = {};
  for (const code of ["pl", "fi"]) vm.runInContext(fs.readFileSync(process.argv[2].replace(/app\.js$/, `lang/${code}.js`), "utf8"), context);
  const questions = JSON.parse(process.argv[3]);
  for (const code of ["en", "de", "pl", "fi"]) {
    vm.runInContext(`setLanguage(${JSON.stringify(code)})`, context);
    context.__questions = questions;
    result[code] = vm.runInContext("__questions.map(questionText)", context);
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""
QUESTIONS = [
    {"kind": "connect", "question": "connect to 203.0.113.7:443 (tls), named cdn.example.com by the agent (not verified)",
     "destination": "203.0.113.7:443", "port": 443, "protocol": "tls", "claimed": "cdn.example.com"},
    {"kind": "connect", "question": "connect to 192.0.2.10:8443; Allow always: 192.0.2.10:8443 (address only)",
     "destination": "192.0.2.10:8443", "port": 8443, "protocol": "tcp"},
    {"kind": "dns", "question": "look up api.example.com", "name": "api.example.com"},
    {"kind": "name", "question": "use the name other.example.com at 192.0.2.10:443 (an address you opened ...)",
     "name": "other.example.com", "destination": "192.0.2.10:443"},
    {"kind": "http", "question": "POST https://x.example.org/ is asked by rule writes"},
    {"kind": "connect", "question": "connect to 198.51.100.4:22 as an older host says it"},
]


def run(tmp_path):
    driver = tmp_path / "language.js"
    driver.write_text(DRIVER)
    done = subprocess.run(["node", str(driver), str(WEB / "app.js"), json.dumps(QUESTIONS)], capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="needs node")
def test_connection_lookup_and_name_questions_are_said_in_the_pages_language(tmp_path):
    said = run(tmp_path)
    assert said["de"][0] == "Verbindung zu 203.0.113.7:443 (tls) (vom Agenten cdn.example.com genannt, nicht geprüft)"
    assert said["de"][1] == "Verbindung zu 192.0.2.10:8443"
    assert said["de"][2].startswith("den Namen api.example.com auflösen (")
    assert said["de"][3].startswith("den Namen other.example.com bei 192.0.2.10:443 verwenden (")
    assert said["pl"][0].startswith("połącz się z 203.0.113.7:443 (tls) (agent nazywa go cdn.example.com")
    assert said["fi"][2].startswith("selvitä nimi api.example.com (")
    assert said["en"] == [q["question"] for q in QUESTIONS]  # (English: the host's own sentence, with all it says)
    for code in said:  # (another kind, an older host's question without its fields: as the host says it)
        assert said[code][4:] == [QUESTIONS[4]["question"], QUESTIONS[5]["question"]]

