#!/bin/sh
# apt-get update on a GitHub runner (the workflows' every "apt-get update" on the runner itself): an APT source of the
# runner image that nothing here installs from - packages.microsoft.com, which answered 403 "no longer signed" on
# 2026-12-15 and failed the update with exit 100 - is left out first; the update is tried three times.
# APT_SOURCES_DIR, SUDO, APT_GET and CI_APT_DELAY: for the test (tests/test_ci_apt_update.py).
set -u
dir=${APT_SOURCES_DIR:-/etc/apt/sources.list.d}
sudo_=${SUDO-sudo}
apt=${APT_GET:-apt-get}
delay=${CI_APT_DELAY:-10}
for source in "$dir"/*; do
    [ -f "$source" ] || continue
    if grep -qs 'packages\.microsoft\.com' "$source"; then
        $sudo_ rm -f "$source"
        echo "ci_apt_update: left out $source (packages.microsoft.com: nothing is installed from it)"
    fi
done
tries=0
until $sudo_ $apt update -q; do
    tries=$((tries + 1))
    if [ "$tries" -ge 3 ]; then
        echo "ci_apt_update: apt-get update failed three times" >&2
        exit 1
    fi
    sleep $((tries * delay))
done
