# sandbox-ai's workbench (--service bench): what every shell of `ssh bench` gets - /etc/bash.bashrc reads it first,
# also for a command (ssh bench CMD), and a login shell from /etc/profile.d. Debian's tools then work as root at once:
# apt-get install -y, pip install (into the system: /etc/pip.conf), npm install -g, cargo; each trusts the system's
# certificates, the run's CA among them (bench-service puts it there at every start).
if [ -z "${SANDBOX_AI_BENCH:-}" ]; then
    export SANDBOX_AI_BENCH=1
    export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/root/.cargo/bin:/root/.local/bin"
    export DEBIAN_FRONTEND=noninteractive PIP_BREAK_SYSTEM_PACKAGES=1 PIP_ROOT_USER_ACTION=ignore
    for variable in SSL_CERT_FILE REQUESTS_CA_BUNDLE CURL_CA_BUNDLE GIT_SSL_CAINFO PIP_CERT CARGO_HTTP_CAINFO \
            NODE_EXTRA_CA_CERTS; do
        export "$variable=/etc/ssl/certs/ca-certificates.crt"
    done
    unset variable
fi
