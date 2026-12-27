"""scripts/publish_release.py and HTTP 404 (class review R5-11): a write the server answers 404 is an error, never
"uploaded"; a 404 on creating the release names both causes (the tag is not pushed, or the token or repository is
wrong - GitHub answers 404 for a token without rights). Against a local fake API through the script itself."""
import hashlib
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "publish_release.py"


def fake_api(answers):
    """A Gitea-shaped API: ANSWERS maps (method, path prefix) to (status, document)."""
    seen = []

    class Api(http.server.BaseHTTPRequestHandler):
        def answer(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(length)
            seen.append((self.command, self.path))
            path = self.path.split("?")[0]
            for (method, prefix), (status, document) in answers.items():
                if method == self.command and path.startswith(prefix):
                    break
            else:
                status, document = 404, {"message": "not found"}
            body = json.dumps(document).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = do_PATCH = do_DELETE = answer

        def log_message(self, *args):
            pass

    httpd = http.server.HTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, seen


def dist(tmp_path):
    out = tmp_path / "dist"
    out.mkdir()
    (out / "sandbox-ai.pyz").write_bytes(b"pyz")
    (out / "SHA256SUMS").write_text(f"{hashlib.sha256(b'pyz').hexdigest()}  sandbox-ai.pyz\n")
    return [out / "SHA256SUMS", out / "sandbox-ai.pyz"]


def publish(port, files, *extra):
    env = dict(os.environ, SANDBOX_AI_TOKEN="fake-token-for-the-test")
    return subprocess.run([sys.executable, str(SCRIPT), "--source", f"http://127.0.0.1:{port}/owner/repo",
                           "--tag", "v9.9.9", "--partial", "--allow-unsigned", *extra, *map(str, files)],
                          capture_output=True, text=True, env=env, timeout=60)


REPO = "/api/v1/repos/owner/repo"


def test_an_upload_answered_404_is_an_error_not_uploaded(tmp_path):
    httpd, seen = fake_api({
        ("GET", f"{REPO}/releases/tags/"): (404, {"message": "not found"}),
        ("GET", f"{REPO}/releases"): (200, []),
        ("POST", f"{REPO}/releases/1/assets"): (404, {"message": "not found"}),
        ("POST", f"{REPO}/releases"): (201, {"id": 1, "draft": True, "assets": []}),
    })
    try:
        done = publish(httpd.server_port, dist(tmp_path), "--draft")
    finally:
        httpd.shutdown()
    text = done.stdout + done.stderr
    assert done.returncode != 0, text
    assert "uploaded" not in text and "is a draft with" not in text, text
    assert "404" in text, text


def test_a_404_on_creating_the_release_names_the_tag_and_the_token(tmp_path):
    httpd, seen = fake_api({
        ("GET", f"{REPO}/releases/tags/"): (404, {"message": "not found"}),
        ("GET", f"{REPO}/releases"): (200, []),
        ("POST", f"{REPO}/releases"): (404, {"message": "not found"}),
    })
    try:
        done = publish(httpd.server_port, dist(tmp_path))
    finally:
        httpd.shutdown()
    text = done.stdout + done.stderr
    assert done.returncode != 0, text
    assert "v9.9.9" in text and "token" in text and "repository" in text, text
