"""Files through the web service (0.2.87; audit r3 W4 rest, R11 rest): a session's archive and a file of a sandbox's
folder go up and down as streams - never as a request's JSON body (1 MiB) - through the real service on HTTPS. An
upload is a private file (0600) of the service until the command it was sent for read it; its size limit and the
disk's room are said before a byte is sent; a download is the command's own output, nothing is kept here."""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_web import (FAKE_DOM, LoopbackHTTPS, code, home, https, logged_in, run_driver, server,  # noqa: F401
                      w)

NODE = pytest.mark.skipif(not shutil.which("node"), reason="needs node")
BIG = os.urandom(1 << 20) * 3 + b"tail"  # (3 MiB and a bit: three times what a JSON request may have)


@pytest.fixture
def signed_in(server):
    status, headers, body = https(server, "POST", "/api/login", {"user": "admin", "password": "correct horse battery",
                                                                 "code": code(server["secret"])})
    assert status == 200, body
    server["cookie"], server["csrf"] = headers["Set-Cookie"].split(";")[0], json.loads(body)["csrf"]
    api = w.Handler.service.api
    server["api"], server["fed"] = api, []

    def file_runner(host, args, source, timeout=3600):
        with open(source, "rb") as stream:
            data = stream.read()
        server["fed"].append((host, args, hashlib.sha256(data).hexdigest(), stat.S_IMODE(os.stat(source).st_mode)))
        return server.get("answer", (0, json.dumps({"name": "web", "asked": [], "bytes": len(data)}), ""))
    api.file_runner = file_runner
    return server


def put(server, data, headers=None, length=None):
    connection = LoopbackHTTPS(server["port"], server["context"])
    sent = {"Origin": f"https://localhost:{server['port']}", "Cookie": server["cookie"],
            "X-CSRF-Token": server["csrf"], "Content-Type": "application/octet-stream",
            "Content-Length": str(len(data) if length is None else length), **(headers or {})}
    connection.putrequest("PUT", "/api/uploads", skip_host="Host" in sent)
    for key, value in sent.items():
        if value is not None:
            connection.putheader(key, value)
    connection.endheaders()
    try:
        connection.send(data)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def post(server, path, body):
    status, _, out = https(server, "POST", path, body, {"Cookie": server["cookie"], "X-CSRF-Token": server["csrf"]})
    return status, json.loads(out)


def kept():
    return sorted(os.listdir(w.upload_dir()))


def test_the_limit_and_the_room_are_said_before_anything_is_sent(signed_in):
    status, _, out = https(signed_in, "GET", "/api/uploads", headers={"Cookie": signed_in["cookie"]})
    answer = json.loads(out)
    assert status == 200 and answer["limit"] == w.UPLOAD_LIMIT and 0 <= answer["free"] <= answer["limit"], answer
    assert answer["kept_seconds"] == w.UPLOAD_KEPT


def test_an_archive_larger_than_a_request_goes_up_and_is_imported_from_the_services_private_file(signed_in):
    status, answer = put(signed_in, BIG)
    assert status == 200 and answer["bytes"] == len(BIG), answer
    files = kept()
    assert len(files) == 1 and stat.S_IMODE(os.stat(w.upload_dir() / files[0]).st_mode) == 0o600
    assert stat.S_IMODE(os.stat(w.upload_dir()).st_mode) == 0o700
    # the check reads it (and keeps it for the import), the import reads it and removes it
    status, out = post(signed_in, "/api/hosts/local/session-import", {"upload": answer["upload"], "check": True})
    assert status == 200 and out["bytes"] == len(BIG) and len(kept()) == 1, out
    status, out = post(signed_in, "/api/hosts/local/session-import", {"upload": answer["upload"], "check": False})
    assert status == 400 and out["confirm"] == "session-import" and len(kept()) == 1
    status, out = post(signed_in, "/api/hosts/local/session-import",
                       {"upload": answer["upload"], "check": False, "as": "web-2", "confirm": True})
    assert status == 200 and kept() == [], "imported: the archive is not kept here any longer"
    digest = hashlib.sha256(BIG).hexdigest()
    assert signed_in["fed"] == [
        ("local", ["session", "import", "--json", "--check", "--", "-"], digest, 0o600),
        ("local", ["session", "import", "--json", "--as", "web-2", "--yes", "--", "-"], digest, 0o600)]
    status, out = post(signed_in, "/api/hosts/local/session-import", {"upload": answer["upload"], "check": True})
    assert status == 404 and out["code"] == "upload-gone", out


def test_an_upload_is_refused_before_a_byte_when_it_is_too_large_or_the_disk_has_no_room(signed_in, monkeypatch):
    monkeypatch.setattr(w, "UPLOAD_LIMIT", 1000)
    status, out = put(signed_in, b"x" * 10, length=1001)
    assert status == 413 and out["code"] == "upload-too-large" and out["params"]["limit"] == "1000", out
    monkeypatch.setattr(w, "UPLOAD_LIMIT", 16 << 30)
    monkeypatch.setattr(w, "upload_room", lambda: 5)
    status, out = put(signed_in, b"x" * 10)
    assert status == 507 and out["code"] == "no-space" and out["params"] == {"free": "5", "size": "10"}, out
    assert kept() == []


def test_an_upload_needs_the_login_this_page_and_its_token_and_what_ends_early_is_removed(signed_in, monkeypatch):
    for headers, wanted in (({"Cookie": "x=y"}, 401), ({"X-CSRF-Token": "nope"}, 403),
                            ({"Origin": "https://evil.example"}, 403), ({"Host": "evil.example"}, 421)):
        status, out = put(signed_in, b"data", headers)
        assert status == wanted, (headers, status, out)
    assert kept() == []
    monkeypatch.setattr(w, "UPLOAD_IDLE", 1)
    connection = LoopbackHTTPS(signed_in["port"], signed_in["context"])
    connection.putrequest("PUT", "/api/uploads")
    for key, value in {"Origin": f"https://localhost:{signed_in['port']}", "Cookie": signed_in["cookie"],
                       "X-CSRF-Token": signed_in["csrf"], "Content-Length": "100"}.items():
        connection.putheader(key, value)
    connection.endheaders()
    connection.send(b"only this much")  # (and then nothing: the piece's time runs out)
    try:
        status = connection.getresponse().status
    except (OSError, ConnectionError, Exception):  # noqa: BLE001 - the service may hang up without an answer
        status = None
    connection.close()
    assert status != 200 and kept() == [], "nothing of a half upload stays"


def test_an_upload_nobody_used_is_dropped_by_the_page_or_after_its_time(signed_in):
    status, first = put(signed_in, b"one")
    status, second = put(signed_in, b"two")
    assert len(kept()) == 2
    status, out = post(signed_in, f"/api/uploads/{first['upload']}/drop", {})
    assert status == 200 and out == {"dropped": True} and len(kept()) == 1
    assert w.sweep_uploads(now=w.time.monotonic() + w.UPLOAD_KEPT + 5) == 1 and kept() == []
    status, _ = put(signed_in, b"three")
    assert w.sweep_uploads(everything=True) == 1 and kept() == [], "the service's start and end leave none"


def test_a_file_goes_into_a_sandboxs_folder_of_a_host_and_never_over_one_without_a_yes(signed_in):
    status, answer = put(signed_in, BIG)
    body = {"upload": answer["upload"], "root": "/home/u/proj", "name": "data/big.bin"}
    signed_in["answer"] = (1, "", "sandbox-ai folder: data/big.bin is there already: nothing was written "
                                  "(--replace writes over it)\n")
    status, out = post(signed_in, "/api/hosts/local/folder-put", body)
    assert status == 409 and out["code"] == "file-there" and len(kept()) == 1, out
    status, out = post(signed_in, "/api/hosts/local/folder-put", {**body, "replace": True})
    assert status == 400 and out["confirm"] == "file-replace" and len(kept()) == 1, out
    signed_in["answer"] = (0, json.dumps({"name": "data/big.bin", "bytes": len(BIG)}), "")
    status, out = post(signed_in, "/api/hosts/local/folder-put", {**body, "replace": True, "confirm": True})
    assert status == 200 and out["bytes"] == len(BIG) and kept() == [], out
    assert signed_in["fed"][-1][:2] == ("local", ["folder", "put", "--root", "/home/u/proj", "--replace", "--json",
                                                  "--", "data/big.bin"])
    for bad in ({"name": "../x"}, {"name": "/etc/passwd"}, {"name": "a//b"}, {"root": "relative"}, {"name": ""}):
        status, out = post(signed_in, "/api/hosts/local/folder-put", {**body, **bad})
        assert status in (400, 404), (bad, out)


def download(server, path, headers=None):
    connection = LoopbackHTTPS(server["port"], server["context"])
    connection.request("GET", path, headers={"Cookie": server["cookie"], **(headers or {})})
    response = connection.getresponse()
    try:
        data = response.read()
    except Exception as exc:  # noqa: BLE001 - a download that ended early: http.client says so
        data = exc
    connection.close()
    return response.status, dict(response.getheaders()), data


def streamer_of(server, script):
    """The command whose output is the download: a stand-in that prints as SCRIPT says (the words it got recorded)."""
    asked = []

    def streamer(host, args):
        asked.append((host, args))
        return subprocess.Popen([sys.executable, "-c", script], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, start_new_session=True)
    server["api"].streamer = streamer
    return asked


def test_a_sessions_archive_comes_down_as_the_commands_own_output_asked_first(signed_in):
    asked = streamer_of(signed_in, "import sys; sys.stdout.buffer.write(b'\\x1f\\x8b' + b'A' * (3 << 20))")
    status, _, out = download(signed_in, "/api/hosts/local/starts/web/session-archive")
    assert status == 400 and json.loads(out)["confirm"] == "session-export" and asked == []
    status, headers, data = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1&with_workspace=1")
    assert status == 200 and data == b"\x1f\x8b" + b"A" * (3 << 20), (status, len(data))
    assert headers["Content-Disposition"] == 'attachment; filename="web.tar.gz"', headers
    assert headers["Content-Type"] == "application/gzip" and headers["X-Content-Type-Options"] == "nosniff"
    assert asked == [("local", ["session", "export", "web", "-", "--with-workspace"])]
    assert os.listdir(w.upload_dir()) == [], "a download keeps nothing here"
    for path, cookie, wanted in (("/api/hosts/local/starts/web/session-archive?confirm=1", "x=y", 401),
                                 ("/api/hosts/nohost/starts/web/session-archive?confirm=1", None, 404),
                                 ("/api/hosts/local/starts/-x/session-archive?confirm=1", None, 400)):
        status, _, out = download(signed_in, path, {"Cookie": cookie} if cookie else None)
        assert status == wanted, (path, status, out)
    status, _, out = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1",
                              {"Sec-Fetch-Site": "cross-site"})
    assert status == 403, "another site's link never starts a download"
    assert len(asked) == 1


def test_a_command_that_fails_is_a_refusal_with_its_words_and_one_that_fails_late_is_never_a_whole_file(signed_in):
    streamer_of(signed_in, "import sys; sys.stderr.write('sandbox-ai session export: no session web\\n'); sys.exit(1)")
    status, _, out = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1")
    answer = json.loads(out)
    assert status == 502 and answer["code"] == "command-failed" and "no session web" in answer["error"], answer
    streamer_of(signed_in, "import sys; sys.stdout.buffer.write(b'half'); sys.stdout.flush(); sys.exit(3)")
    status, _, data = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1")
    assert status == 200 and isinstance(data, Exception), "the browser is told the download failed (no closing chunk)"


def test_a_file_of_a_sandboxs_folder_comes_down(signed_in):
    asked = streamer_of(signed_in, "import sys; sys.stdout.buffer.write(b'report')")
    status, headers, data = download(signed_in, "/api/hosts/local/folder-file?root=/home/u/proj&name=out/re%20port.txt")
    assert status == 200 and data == b"report", (status, data)
    assert headers["Content-Disposition"] == 'attachment; filename="re_port.txt"', headers
    assert asked == [("local", ["folder", "get", "--root", "/home/u/proj", "--", "out/re port.txt"])]
    for query in ("root=/home/u/proj&name=../x", "root=rel&name=x", "name=x", "root=/home/u/proj"):
        status, _, out = download(signed_in, f"/api/hosts/local/folder-file?{query}")
        assert status == 400, (query, out)
    assert len(asked) == 1


def test_a_sandboxs_folder_is_listed_and_what_a_sandbox_wrote_there_is_taken(logged_in):
    listing = {"path": "out", "entries": [{"name": "a", "kind": "file", "size": 3}], "more": False}
    logged_in.runner.answers[("folder", "list")] = (0, json.dumps(listing), "")
    status, out = logged_in("POST", "/api/hosts/local/folder-list", {"root": "/home/u/proj", "at": "out"})
    assert status == 200 and out == listing
    assert logged_in.runner.calls[-1] == ("local", ["folder", "list", "--root", "/home/u/proj", "--json", "--", "out"])
    logged_in.runner.answers[("folder", "own")] = (1, json.dumps({"changed": 2, "skipped": [], "problems": ["x: no"]}), "")
    status, out = logged_in("POST", "/api/hosts/local/folder-own", {"root": "/home/u/proj", "names": ["out", "b/c"]})
    assert status == 200 and out["changed"] == 2 and out["problems"] == ["x: no"], out
    assert logged_in.runner.calls[-1] == ("local", ["folder", "own", "--root", "/home/u/proj", "--json", "--", "out",
                                                    "b/c"])
    for bad in ({"names": []}, {"names": ["../x"]}, {"names": "out"}, {"root": "x", "names": ["a"]}):
        status, out = logged_in("POST", "/api/hosts/local/folder-own", {"root": "/home/u/proj", **bad})
        assert status == 400, (bad, out)


# -- a download the page asks for once: its command runs one time (a session's export pauses the session for its
#    snapshot: a second run beside the first would find it paused) --------------------------------------------------

def test_a_prepared_download_runs_its_command_once_and_is_fetched_by_its_id(signed_in):
    asked = streamer_of(signed_in, "import sys; sys.stdout.buffer.write(b'abc' * 100000)")
    status, _, out = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1&prepare=1")
    ready = json.loads(out)
    assert status == 200 and ready["name"] == "web.tar.gz" and w.UPLOAD_ID.fullmatch(ready["download"]), ready
    status, headers, data = download(signed_in, f"/api/downloads/{ready['download']}")
    assert status == 200 and data == b"abc" * 100000 and len(asked) == 1, (status, len(asked))
    assert headers["Content-Disposition"] == 'attachment; filename="web.tar.gz"'
    # its id counts once, and only with a login
    status, _, out = download(signed_in, f"/api/downloads/{ready['download']}")
    assert status == 404 and json.loads(out)["code"] == "upload-gone", out
    status, _, out = download(signed_in, "/api/downloads/" + "x" * 32, {"Cookie": "x=y"})
    assert status == 401, out


def test_a_prepared_download_that_fails_says_so_as_a_refusal_and_keeps_nothing(signed_in):
    streamer_of(signed_in, "import sys; sys.stderr.write('sandbox-ai session: no session web here\\n'); sys.exit(2)")
    status, _, out = download(signed_in, "/api/hosts/local/starts/web/session-archive?confirm=1&prepare=1")
    assert status != 200 and "no session web here" in json.loads(out)["error"] and not w.DOWNLOADS, out


def test_a_prepared_download_nobody_fetches_is_ended(signed_in, monkeypatch):
    monkeypatch.setattr(w, "DOWNLOAD_WAIT", 0.3)
    streamer_of(signed_in, "import sys, time; sys.stdout.buffer.write(b'x' * 10); sys.stdout.flush(); time.sleep(60)")
    status, _, out = download(signed_in, "/api/hosts/local/folder-file?root=/home/u/proj&name=a.txt&prepare=1")
    ready = json.loads(out)
    assert status == 200 and ready["name"] == "a.txt", ready
    process = w.DOWNLOADS[ready["download"]]["process"]
    for _ in range(100):
        if process.poll() is not None and not w.DOWNLOADS:
            break
        time.sleep(0.1)
    assert process.poll() is not None and not w.DOWNLOADS
    status, _, out = download(signed_in, f"/api/downloads/{ready['download']}")
    assert status == 404, out


def test_what_a_cut_off_read_must_remove_is_gone_before_the_other_end_sees_the_cut(tmp_path):
    """The race of the test above (it failed about every second run, 2026-12-26): at an upload's deadline the
    service's Reaper shut the connection down, the browser saw its end at once, and the half file was removed only
    a moment later by the reading thread. The Reaper now runs the read's own clean-up BEFORE it shuts the socket."""
    import socket
    ours, theirs = socket.socketpair()
    half = tmp_path / "half.part"
    half.write_bytes(b"only this much")
    seen = []

    def before():
        theirs.setblocking(False)
        try:
            seen.append(theirs.recv(1))  # (b"": the other end already saw the cut)
        except BlockingIOError:
            seen.append("open")
        half.unlink()
    with pytest.raises(TimeoutError):
        with w.REAPER.bounded(ours, w.time.monotonic() + 0.2, before=before):
            ours.recv(1)
    assert seen == ["open"] and not half.exists()
    ours.close()
    theirs.close()


def test_an_uploads_half_file_is_what_its_deadline_removes_first(signed_in, monkeypatch):
    """Through the route: the service's own removal is slowed down, so only the Reaper's clean-up before the cut
    can have removed the half file when the client sees the connection end."""
    monkeypatch.setattr(w, "UPLOAD_IDLE", 1)
    real, gate = w.os.unlink, __import__("threading").Event()

    def slow(path, *args, **kwargs):
        if str(path).endswith(".part") and __import__("threading").current_thread().name != "web-deadlines":
            gate.wait(5)  # (the reading thread's own removal: late)
        return real(path, *args, **kwargs)
    monkeypatch.setattr(w.os, "unlink", slow)
    connection = LoopbackHTTPS(signed_in["port"], signed_in["context"])
    connection.putrequest("PUT", "/api/uploads")
    for key, value in {"Origin": f"https://localhost:{signed_in['port']}", "Cookie": signed_in["cookie"],
                       "X-CSRF-Token": signed_in["csrf"], "Content-Length": "100"}.items():
        connection.putheader(key, value)
    connection.endheaders()
    connection.send(b"only this much")
    try:
        connection.getresponse()
    except Exception:  # noqa: BLE001 - cut off without an answer
        pass
    left = kept()
    gate.set()
    connection.close()
    assert left == [], "the half upload was still there when the connection's end was seen"


def test_a_file_a_service_wrote_comes_down_and_its_logs_files_and_restart_are_that_hosts(signed_in):
    """A capture of the pcap service (sandbox-ai service files|get on the start's host): the name as listed there, a
    pcap's own media type; its output (logs --service) and its restart through the same host's sandbox-ai."""
    asked = streamer_of(signed_in, "import sys; sys.stdout.buffer.write(b'\\xd4\\xc3\\xb2\\xa1pcap')")
    status, headers, data = download(signed_in, "/api/hosts/local/starts/web/service-file?name=pcap-20261226-100230%2Fcapture.pcap0")
    assert status == 200 and data == b"\xd4\xc3\xb2\xa1pcap", (status, data)
    assert headers["Content-Disposition"] == 'attachment; filename="capture.pcap0"'
    assert headers["Content-Type"] == "application/vnd.tcpdump.pcap"
    assert asked == [("local", ["service", "get", "--to", "-", "--", "web", "pcap-20261226-100230/capture.pcap0"])]
    for query in ("name=../x", "name=pcap/capture.pcap0", "", "name=pcap-20261226-100230%2F..%2Fx"):
        status, _, out = download(signed_in, f"/api/hosts/local/starts/web/service-file?{query}")
        assert status == 400, (query, out)
    assert len(asked) == 1


def test_a_services_files_logs_and_restart_go_to_its_host(logged_in):
    listing = {"ok": True, "start": "web", "files": [{"name": "pcap-20261226-100230/capture.pcap0", "size": 24}]}
    logged_in.runner.answers[("service", "files")] = (0, json.dumps(listing), "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/services/files", {})
    assert status == 200 and out["files"] == listing["files"]
    assert logged_in.runner.calls[-1] == ("local", ["service", "files", "--json", "--", "web"])
    logged_in.runner.answers[("logs", "web")] = (0, json.dumps({"ok": True, "lines": ["a"], "state": "exited", "exit": 1}), "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/services/logs", {"name": "pcap", "lines": 50})
    assert status == 200 and out["lines"] == ["a"], out
    assert logged_in.runner.calls[-1] == ("local", ["logs", "web", "--service", "pcap", "--lines", "50", "--json"])
    logged_in.runner.answers[("service", "restart")] = (0, json.dumps({"ok": True, "restarted": True}), "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/services/restart", {"name": "pcap"})
    assert status == 200 and logged_in.runner.calls[-1] == ("local", ["service", "restart", "--json", "--", "web", "pcap"])
    for path, body in (("services/logs", {"name": "Bad"}), ("services/logs", {"name": "pcap", "lines": 0}),
                       ("services/restart", {"name": "-x"})):
        status, _ = logged_in("POST", f"/api/hosts/local/starts/web/{path}", body)
        assert status == 400


def test_a_host_too_old_for_the_new_service_keys_offers_its_update_and_the_question_names_each_capability(logged_in):
    """A host before 0.2.88 refuses cap= ("expected KEY=VALUE with KEY one of ..."): host-too-old, so the page offers
    its update right there; the page's question names what each capability allows (from /api/policy)."""
    logged_in.runner.answers[("service", "add")] = (1, json.dumps({"ok": False, "error": (
        "--service pcap: expected KEY=VALUE with KEY one of image port ready ready-timeout env secret data keep user "
        "read-only memory cpus pids device")}), "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/services", {"spec": "pcap:cap=NET_RAW,files=/pcap",
                                                                             "confirm": True})
    assert status == 409 and out["code"] == "host-too-old" and "cap= files=" in out["error"], out
    logged_in.runner.answers[("service", "add")] = (1, json.dumps({"ok": False, "error": "--service db: no image"}), "")
    status, out = logged_in("POST", "/api/hosts/local/starts/web/services", {"spec": "db:cap=NET_RAW", "confirm": True})
    assert status == 200 and out["ok"] is False and "no image" in out["error"], "any other refusal: as it said it"
    status, out = logged_in("GET", "/api/policy")
    assert out["capabilities"]["NET_RAW"].startswith("reads every packet") and "ALL" in out["capabilities"]
    script = (Path(__file__).resolve().parents[1] / "sandbox" / "web" / "app.js").read_text()
    assert "state.policy.capabilities" in script and "Capabilities for this service alone (the agent gets none)" in script


def test_a_host_known_to_be_older_is_told_before_anything_runs_there():
    """NEWER: what only 0.2.88 knows - a --service value with cap= (or pcap), logs --service, service files - is
    refused for a host known to be older with its update offered, before it is sent."""
    newer = [what for since, what, test in w.NEWER if since == w.SERVICES_SINCE and "service" in what]
    assert len(newer) == 2
    tests = [test for since, what, test in w.NEWER if since == w.SERVICES_SINCE and "service" in what]
    assert tests[0](["claude", "--service", "pcap"]) and tests[0](["claude", "--service=db:image=x,cap=NET_RAW"])
    assert tests[0](["service", "add", "--json", "--", "web", "db:image=x,cmd=a b"])
    assert not tests[0](["claude", "--service", "db:image=postgres,port=5432"])
    assert tests[1](["logs", "web", "--service", "pcap", "--json"]) and tests[1](["service", "files", "--json"])
    assert not tests[1](["service", "add", "--json"])
