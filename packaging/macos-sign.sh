# shellcheck shell=bash
# The ad-hoc signature of sandbox-ai.app (scripts/build_macos_app.sh, step 5); a function of its own so that
# tests/test_macos_sign.py can run it with a stand-in codesign. Needs die and note from the caller (bash 3.2 is enough).
#
# Why a failed signature stops the build on Apple silicon and not on Intel: the kernel (AMFI) refuses to run native
# arm64 code without a valid signature, and an ad-hoc one is enough; an unsigned arm64 app is killed at launch.
# Apple's Platform Security Guide, "Rosetta 2 on a Mac with Apple silicon"
# (support.apple.com/guide/security/secebb113be1/web): a Mac with Apple silicon does not permit native arm64 code to
# execute unless a valid signature is attached, while translated x86_64 code runs with no signature information at
# all; Intel Macs have never required one (eclecticlight.co/2020/08/22/apple-silicon-macs-will-require-signed-code/).
# On Intel the unsigned app still runs (after: xattr -dr com.apple.quarantine sandbox-ai.app), so there the build only
# warns.

# ad_hoc_sign APP ARCH LOGFILE
ad_hoc_sign() {
  local app=$1 arch=$2 log=$3
  if codesign --force --deep --sign - "$app" 2>"$log"; then
    return 0
  fi
  if [[ $arch == arm64 ]]; then
    cat "$log" >&2
    die "ad-hoc signing failed, and an unsigned app does not run on Apple silicon (the kernel kills it at launch), so no disk image is built (is codesign from Xcode's command line tools installed? see the output above)"
  fi
  note "ad-hoc signing failed (on this Intel Mac the app still runs after: xattr -dr com.apple.quarantine sandbox-ai.app):"
  cat "$log" >&2
}
