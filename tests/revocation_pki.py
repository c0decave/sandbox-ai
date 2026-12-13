"""The PKI of the revocation tests: a private CA that can revoke (openssl ca), leaves with an OCSP responder and a CRL
distribution point in them (a small HTTP server in the TEST process; the responses are made by `openssl ocsp`, the CRL by
`openssl ca -gencrl`), and what the clients' matrix (tests/test_tls_clients_through_proxy.py) needs of a server of each
kind of failure."""
import http.server
import socketserver
import subprocess
import threading
from pathlib import Path

from test_upstream_certificates import Authority, CONFIG, Handler, serve, server_context  # noqa: F401

CA_CONFIG = CONFIG.replace("default_md = sha256", "default_md = sha256\ncrlnumber = crlnumber\ndefault_crl_days = 1")


class RevokingAuthority(Authority):
    """An Authority whose CA can sign OCSP responses and CRLs and revoke what it made."""

    def __init__(self, directory):
        super().__init__(directory)
        (self.directory / "ca.cnf").write_text(CA_CONFIG)
        (self.directory / "crlnumber").write_text("01\n")

    def private_ca(self, name="Private Test CA"):
        self.run("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", "ca.key",
                 "-out", "ca.pem", "-days", "30", "-subj", f"/CN={name}", "-addext", "basicConstraints=critical,CA:TRUE",
                 "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        return self.directory / "ca.pem"

    def leaf(self, common_name, names, ocsp=None, crl=None, staple=False, dates=None, md=None):
        """(certificate, key) of the private CA with the extensions asked for: OCSP, CRL (URLs), staple (must-staple)."""
        self.count += 1
        stem = f"leaf{self.count}"
        extensions = ["-addext", "subjectAltName=" + ",".join(f"DNS:{name}" for name in names)] if names else []
        if ocsp:
            extensions += ["-addext", f"authorityInfoAccess=OCSP;URI:{ocsp}"]
        if crl:
            extensions += ["-addext", f"crlDistributionPoints=URI:{crl}"]
        if staple:
            extensions += ["-addext", "tlsfeature=status_request"]
        self.run("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-keyout", f"{stem}.key",
                 "-out", f"{stem}.csr", "-subj", f"/CN={common_name}", *extensions, "-config", "ca.cnf")
        sign = ["ca", "-batch", "-config", "ca.cnf", "-in", f"{stem}.csr", "-out", f"{stem}.pem", "-notext",
                "-cert", "ca.pem", "-keyfile", "ca.key"]
        sign += ["-startdate", dates[0], "-enddate", dates[1]] if dates else ["-days", "30"]
        if md:
            sign += ["-md", md]
        self.run(*sign)
        return self.directory / f"{stem}.pem", self.directory / f"{stem}.key"

    def revoke(self, certificate, reason="keyCompromise"):
        self.run("ca", "-config", "ca.cnf", "-revoke", str(certificate), "-cert", "ca.pem", "-keyfile", "ca.key",
                 "-crl_reason", reason)

    def crl(self):
        """The CRL of the CA as DER, made now."""
        self.run("ca", "-gencrl", "-config", "ca.cnf", "-cert", "ca.pem", "-keyfile", "ca.key", "-out", "crl.pem")
        self.run("crl", "-in", "crl.pem", "-outform", "DER", "-out", "crl.der")
        return (self.directory / "crl.der").read_bytes()

    def ocsp_answer(self, request, signer=None):
        """The OCSP response (DER) to REQUEST (DER) from the CA's index; SIGNER: (certificate, key) of another signer."""
        (self.directory / "req.der").write_bytes(request)
        certificate, key = signer or ("ca.pem", "ca.key")
        subprocess.run(["openssl", "ocsp", "-reqin", "req.der", "-index", "index.txt", "-CA", "ca.pem", "-rsigner",
                        str(certificate), "-rkey", str(key), "-ndays", "1", "-respout", "resp.der"], cwd=self.directory,
                       check=True, capture_output=True)
        return (self.directory / "resp.der").read_bytes()


class Responder:
    """The OCSP responder and the CRL server of a CA, one HTTP server on a port of this host. MODE: "ok" answers,
    "down" closes every connection, "garbage" answers nonsense, "huge" answers more than any limit, "slow" waits.
    Every request is counted in SEEN (what the proxy fetched, and how)."""

    def __init__(self, authority, mode="ok"):
        self.authority, self.mode, self.seen = authority, mode, []
        self.signer = None
        outer = self

        class Mine(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *args):
                pass

            def respond(self, body, kind):
                self.send_response(200)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_any(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                outer.seen.append((self.command, self.path, len(body)))
                if outer.mode == "down":
                    self.connection.close()
                    return
                if outer.mode == "slow":
                    import time
                    time.sleep(30)
                    return
                if outer.mode == "garbage":
                    self.respond(b"this is no response", "text/plain")
                    return
                if outer.mode == "huge":
                    self.respond(b"\0" * (9 << 20), "application/octet-stream")
                    return
                if self.path.startswith("/ocsp"):
                    self.respond(outer.authority.ocsp_answer(body, outer.signer), "application/ocsp-response")
                elif self.path.startswith("/crl"):
                    self.respond(outer.authority.crl(), "application/pkix-crl")
                else:
                    self.send_error(404)

            do_GET = do_POST = handle_any

        class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

        self.server = Server(("127.0.0.1", 0), Mine)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def ocsp_url(self):
        return f"http://127.0.0.1:{self.port}/ocsp"

    @property
    def crl_url(self):
        return f"http://127.0.0.1:{self.port}/crl"

    def count(self, prefix):
        return len([1 for _, path, _ in self.seen if path.startswith(prefix)])

    def close(self):
        self.server.shutdown()
        self.server.server_close()
